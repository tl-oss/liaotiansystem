import socket
import threading
import json
import struct
import time
import sqlite3
import hashlib
import os


class ChatServer:
    DB_FILE = "chatroom.db"

    def __init__(self, host="0.0.0.0", port=9999):
        self.host = host
        self.port = port
        self.server_socket = None
        self.clients = {}
        self.lock = threading.Lock()
        self.running = False
        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.DB_FILE)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nickname TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                msg_type TEXT NOT NULL,
                sender TEXT NOT NULL,
                target TEXT,
                content TEXT,
                image_data TEXT,
                filename TEXT,
                timestamp TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        conn.close()
        print("[数据库] 初始化完成")

    def _hash_password(self, password, salt=None):
        if salt is None:
            salt = os.urandom(16).hex()
        hashed = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000
        ).hex()
        return hashed, salt

    def _register_user(self, nickname, password):
        conn = sqlite3.connect(self.DB_FILE)
        try:
            c = conn.cursor()
            c.execute("SELECT id FROM users WHERE nickname = ?", (nickname,))
            if c.fetchone():
                return False, "该昵称已被注册"
            hashed, salt = self._hash_password(password)
            c.execute(
                "INSERT INTO users (nickname, password_hash, salt) VALUES (?, ?, ?)",
                (nickname, hashed, salt),
            )
            conn.commit()
            return True, "注册成功"
        except sqlite3.IntegrityError:
            return False, "该昵称已被注册"
        finally:
            conn.close()

    def _verify_user(self, nickname, password):
        conn = sqlite3.connect(self.DB_FILE)
        try:
            c = conn.cursor()
            c.execute(
                "SELECT password_hash, salt FROM users WHERE nickname = ?",
                (nickname,),
            )
            row = c.fetchone()
            if row is None:
                return False, "账号不存在，请先注册"
            stored_hash, salt = row
            hashed, _ = self._hash_password(password, salt)
            if hashed == stored_hash:
                return True, "验证成功"
            return False, "密码错误"
        finally:
            conn.close()

    def _save_message(self, msg_type, sender, target, content, image_data, filename, timestamp):
        conn = sqlite3.connect(self.DB_FILE)
        try:
            c = conn.cursor()
            c.execute(
                "INSERT INTO messages (msg_type, sender, target, content, image_data, filename, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (msg_type, sender, target, content, image_data, filename, timestamp),
            )
            conn.commit()
        finally:
            conn.close()

    def _get_recent_messages(self, count=10):
        conn = sqlite3.connect(self.DB_FILE)
        try:
            c = conn.cursor()
            c.execute(
                "SELECT msg_type, sender, target, content, image_data, filename, timestamp FROM messages ORDER BY id DESC LIMIT ?",
                (count,),
            )
            rows = c.fetchall()
            messages = []
            for row in reversed(rows):
                msg = {
                    "type": row[0],
                    "from": row[1],
                    "to": row[2],
                    "content": row[3],
                    "data": row[4],
                    "filename": row[5],
                    "timestamp": row[6],
                }
                messages.append(msg)
            return messages
        finally:
            conn.close()

    def start(self):
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(50)
        self.running = True
        print(f"[服务器] 已启动，监听 {self.host}:{self.port}")
        try:
            while self.running:
                try:
                    self.server_socket.settimeout(1.0)
                    try:
                        client_socket, address = self.server_socket.accept()
                    except socket.timeout:
                        continue
                    print(f"[服务器] 新连接来自 {address}")
                    t = threading.Thread(
                        target=self._handle_client,
                        args=(client_socket, address),
                        daemon=True,
                    )
                    t.start()
                except Exception as e:
                    if self.running:
                        print(f"[服务器] 接受连接时出错: {e}")
        except KeyboardInterrupt:
            print("\n[服务器] 正在关闭...")
        finally:
            self.stop()

    def stop(self):
        self.running = False
        with self.lock:
            for nickname, info in self.clients.items():
                try:
                    info["socket"].close()
                except Exception:
                    pass
            self.clients.clear()
        if self.server_socket:
            self.server_socket.close()
        print("[服务器] 已关闭")

    def _handle_client(self, client_socket, address):
        nickname = None
        try:
            msg = self._recv_message(client_socket)
            if msg is None:
                client_socket.close()
                return

            msg_type = msg.get("type")

            if msg_type == "register":
                nickname = msg.get("nickname", "").strip()
                password = msg.get("password", "")
                if not nickname or not password:
                    self._send_message(
                        client_socket,
                        {"type": "register_fail", "reason": "昵称和密码不能为空"},
                    )
                    client_socket.close()
                    return
                if len(password) < 4:
                    self._send_message(
                        client_socket,
                        {"type": "register_fail", "reason": "密码长度不能少于4位"},
                    )
                    client_socket.close()
                    return
                with self.lock:
                    if nickname in self.clients:
                        self._send_message(
                            client_socket,
                            {"type": "register_fail", "reason": "该昵称的用户已在线，请更换昵称"},
                        )
                        client_socket.close()
                        return

                ok, reason = self._register_user(nickname, password)
                if ok:
                    self._send_message(
                        client_socket, {"type": "register_ok", "nickname": nickname}
                    )
                    print(f"[服务器] 用户 '{nickname}' 注册成功 ({address})")
                else:
                    self._send_message(
                        client_socket, {"type": "register_fail", "reason": reason}
                    )
                client_socket.close()
                return

            elif msg_type == "login":
                nickname = msg.get("nickname", "").strip()
                password = msg.get("password", "")
                if not nickname or not password:
                    self._send_message(
                        client_socket,
                        {"type": "login_fail", "reason": "昵称和密码不能为空"},
                    )
                    client_socket.close()
                    return

                with self.lock:
                    if nickname in self.clients:
                        self._send_message(
                            client_socket,
                            {"type": "login_fail", "reason": "该昵称已在线，请稍后再试"},
                        )
                        client_socket.close()
                        print(f"[服务器] 昵称 '{nickname}' 已在线，拒绝连接 {address}")
                        return

                ok, reason = self._verify_user(nickname, password)
                if not ok:
                    self._send_message(
                        client_socket, {"type": "login_fail", "reason": reason}
                    )
                    client_socket.close()
                    return

                with self.lock:
                    self.clients[nickname] = {"socket": client_socket, "address": address}

                self._send_message(client_socket, {"type": "login_ok", "nickname": nickname})
                print(f"[服务器] 用户 '{nickname}' 登录成功 ({address})")

                recent = self._get_recent_messages(10)
                if recent:
                    self._send_message(
                        client_socket,
                        {"type": "history", "messages": recent},
                    )

                self._broadcast_user_list()
                self._broadcast_message(
                    {"type": "user_join", "nickname": nickname}, exclude=None
                )

                while self.running:
                    msg = self._recv_message(client_socket)
                    if msg is None:
                        break
                    self._process_message(nickname, msg)
            else:
                client_socket.close()
                return

        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
            print(f"[服务器] 用户 '{nickname}' 连接异常断开 ({address})")
        except Exception as e:
            print(f"[服务器] 处理用户 '{nickname}' 时出错: {e}")
        finally:
            if nickname:
                self._remove_client(nickname)

    def _process_message(self, from_nickname, msg):
        msg_type = msg.get("type")
        timestamp = time.strftime("%H:%M:%S")

        if msg_type == "broadcast":
            forward = {
                "type": "broadcast",
                "from": from_nickname,
                "content": msg["content"],
                "timestamp": timestamp,
            }
            self._save_message(
                "broadcast", from_nickname, None, msg["content"], None, None, timestamp
            )
            self._broadcast_message(forward, exclude=None)

        elif msg_type == "private":
            target = msg.get("to")
            forward = {
                "type": "private",
                "from": from_nickname,
                "to": target,
                "content": msg["content"],
                "timestamp": timestamp,
            }
            self._save_message(
                "private", from_nickname, target, msg["content"], None, None, timestamp
            )
            self._send_to_user(target, forward)
            self._send_to_user(from_nickname, forward)

        elif msg_type == "image":
            target = msg.get("to")
            forward = {
                "type": "image",
                "from": from_nickname,
                "to": target,
                "data": msg["data"],
                "filename": msg.get("filename", "image.png"),
                "timestamp": timestamp,
            }
            self._save_message(
                "image", from_nickname, target, None, msg["data"],
                msg.get("filename", "image.png"), timestamp
            )
            if target:
                self._send_to_user(target, forward)
                self._send_to_user(from_nickname, forward)
            else:
                self._broadcast_message(forward, exclude=None)

    def _remove_client(self, nickname):
        with self.lock:
            if nickname in self.clients:
                try:
                    self.clients[nickname]["socket"].close()
                except Exception:
                    pass
                del self.clients[nickname]
                print(f"[服务器] 用户 '{nickname}' 已下线")

        self._broadcast_user_list()
        self._broadcast_message(
            {"type": "user_leave", "nickname": nickname}, exclude=None
        )

    def _broadcast_message(self, message, exclude=None):
        with self.lock:
            disconnected = []
            for nickname, info in self.clients.items():
                if nickname == exclude:
                    continue
                try:
                    self._send_message(info["socket"], message)
                except Exception:
                    disconnected.append(nickname)

        for nickname in disconnected:
            self._remove_client(nickname)

    def _broadcast_user_list(self):
        with self.lock:
            users = list(self.clients.keys())
        msg = {"type": "user_list", "users": users}
        self._broadcast_message(msg)

    def _send_to_user(self, nickname, message):
        with self.lock:
            info = self.clients.get(nickname)
            if info:
                try:
                    self._send_message(info["socket"], message)
                    return
                except Exception:
                    pass
        print(f"[服务器] 无法发送消息给 '{nickname}'，用户不在线")

    def _send_message(self, sock, message):
        data = json.dumps(message, ensure_ascii=False).encode("utf-8")
        length = struct.pack("!I", len(data))
        sock.sendall(length + data)

    def _recv_message(self, sock):
        try:
            raw_length = self._recv_exact(sock, 4)
            if raw_length is None:
                return None
            length = struct.unpack("!I", raw_length)[0]
            if length > 20 * 1024 * 1024:
                print(f"[服务器] 消息过大 ({length} bytes)，拒绝接收")
                return None
            raw_data = self._recv_exact(sock, length)
            if raw_data is None:
                return None
            return json.loads(raw_data.decode("utf-8"))
        except Exception:
            return None

    def _recv_exact(self, sock, n):
        data = bytearray()
        while len(data) < n:
            try:
                packet = sock.recv(n - len(data))
                if not packet:
                    return None
                data.extend(packet)
            except socket.timeout:
                return None
            except Exception:
                return None
        return bytes(data)


if __name__ == "__main__":
    server = ChatServer(host="0.0.0.0", port=9999)
    server.start()
