import socket
import threading
import json
import struct
import base64
import io
import os
import time
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
from PIL import Image, ImageTk


class ChatClient:
    def __init__(self):
        self.sock = None
        self.nickname = None
        self.connected = False
        self.current_chat = None
        self.chat_history = {}
        self.online_users = []
        self.receive_thread = None

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.app = ctk.CTk()
        self.app.title("多人聊天室 - 登录")
        self.app.geometry("500x450")
        self.app.resizable(False, False)

        self._build_login_ui()
        self.app.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_login_ui(self):
        self.login_frame = ctk.CTkFrame(self.app, corner_radius=15)
        self.login_frame.pack(expand=True, fill="both", padx=30, pady=20)

        ctk.CTkLabel(
            self.login_frame,
            text="多人聊天室",
            font=ctk.CTkFont(size=28, weight="bold"),
        ).pack(pady=(25, 5))

        ctk.CTkLabel(
            self.login_frame,
            text="请登录或注册账号以加入聊天",
            font=ctk.CTkFont(size=13),
            text_color="gray",
        ).pack(pady=(0, 15))

        self.nickname_entry = ctk.CTkEntry(
            self.login_frame,
            placeholder_text="请输入昵称",
            width=300,
            height=40,
            font=ctk.CTkFont(size=14),
        )
        self.nickname_entry.pack(pady=(0, 8))

        self.password_entry = ctk.CTkEntry(
            self.login_frame,
            placeholder_text="请输入密码",
            width=300,
            height=40,
            font=ctk.CTkFont(size=14),
            show="*",
        )
        self.password_entry.pack(pady=(0, 8))

        server_frame = ctk.CTkFrame(self.login_frame, fg_color="transparent")
        server_frame.pack(pady=(0, 8))

        self.host_entry = ctk.CTkEntry(
            server_frame,
            placeholder_text="服务器地址",
            width=200,
            height=40,
            font=ctk.CTkFont(size=14),
        )
        self.host_entry.insert(0, "127.0.0.1")
        self.host_entry.pack(side="left", padx=(0, 5))

        self.port_entry = ctk.CTkEntry(
            server_frame,
            placeholder_text="端口",
            width=95,
            height=40,
            font=ctk.CTkFont(size=14),
        )
        self.port_entry.insert(0, "9999")
        self.port_entry.pack(side="left")

        btn_frame = ctk.CTkFrame(self.login_frame, fg_color="transparent")
        btn_frame.pack(pady=(5, 5))

        self.login_btn = ctk.CTkButton(
            btn_frame,
            text="登  录",
            width=145,
            height=40,
            font=ctk.CTkFont(size=15, weight="bold"),
            fg_color="#1f6aa5",
            hover_color="#155a8a",
            command=self._on_login,
        )
        self.login_btn.pack(side="left", padx=(0, 10))

        self.register_btn = ctk.CTkButton(
            btn_frame,
            text="注  册",
            width=145,
            height=40,
            font=ctk.CTkFont(size=15, weight="bold"),
            fg_color="#6c5ce7",
            hover_color="#5a4bd1",
            command=self._on_register,
        )
        self.register_btn.pack(side="left")

        self.login_status = ctk.CTkLabel(
            self.login_frame,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="red",
        )
        self.login_status.pack(pady=(5, 0))

        self.nickname_entry.bind("<Return>", lambda e: self.password_entry.focus_set())
        self.password_entry.bind("<Return>", lambda e: self._on_login())
        self.host_entry.bind("<Return>", lambda e: self._on_login())
        self.port_entry.bind("<Return>", lambda e: self._on_login())

    def _build_chat_ui(self):
        self.app.title(f"多人聊天室 - {self.nickname}")
        self.app.geometry("1000x700")
        self.app.minsize(900, 600)
        self.app.resizable(True, True)

        if hasattr(self, "login_frame"):
            self.app.focus_set()
            for entry in (self.nickname_entry, self.password_entry, self.host_entry, self.port_entry):
                try:
                    entry.unbind("<Return>")
                except Exception:
                    pass
            self.login_frame.destroy()

        self.main_frame = ctk.CTkFrame(self.app, fg_color="transparent")
        self.main_frame.pack(expand=True, fill="both", padx=5, pady=5)

        self._build_sidebar()
        self._build_chat_area()

    def _build_sidebar(self):
        self.sidebar = ctk.CTkFrame(self.main_frame, width=220, corner_radius=10)
        self.sidebar.pack(side="left", fill="y", padx=(0, 5))
        self.sidebar.pack_propagate(False)

        ctk.CTkLabel(
            self.sidebar,
            text=f"👤 {self.nickname}",
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(padx=10, pady=(15, 5), anchor="w")

        ctk.CTkLabel(
            self.sidebar,
            text="在线用户",
            font=ctk.CTkFont(size=13),
            text_color="gray",
            anchor="w",
        ).pack(padx=10, pady=(5, 5), anchor="w")

        self.group_btn = ctk.CTkButton(
            self.sidebar,
            text="📢 群聊",
            font=ctk.CTkFont(size=14),
            fg_color="#1f6aa5",
            hover_color="#155a8a",
            anchor="w",
            command=lambda: self._switch_chat(None),
        )
        self.group_btn.pack(padx=10, pady=(5, 2), fill="x")

        sep = ctk.CTkFrame(self.sidebar, height=2, fg_color="gray")
        sep.pack(padx=10, pady=8, fill="x")

        self.user_list_frame = ctk.CTkScrollableFrame(
            self.sidebar, fg_color="transparent"
        )
        self.user_list_frame.pack(padx=5, pady=5, fill="both", expand=True)

        self.user_buttons = {}

    def _build_chat_area(self):
        self.chat_frame = ctk.CTkFrame(self.main_frame, corner_radius=10)
        self.chat_frame.pack(side="right", expand=True, fill="both")

        self.chat_header = ctk.CTkLabel(
            self.chat_frame,
            text="📢 群聊",
            font=ctk.CTkFont(size=18, weight="bold"),
            anchor="w",
        )
        self.chat_header.pack(padx=15, pady=(10, 5), anchor="w")

        sep = ctk.CTkFrame(self.chat_frame, height=2, fg_color="gray")
        sep.pack(padx=15, pady=(0, 5), fill="x")

        self.messages_frame = ctk.CTkScrollableFrame(
            self.chat_frame, fg_color="#1a1a2e"
        )
        self.messages_frame.pack(padx=10, pady=5, fill="both", expand=True)
        self.messages_frame._parent_frame.bind(
            "<Configure>",
            lambda e: self.messages_frame._parent_canvas.yview_moveto(1.0),
        )

        input_frame = ctk.CTkFrame(self.chat_frame, fg_color="transparent")
        input_frame.pack(padx=10, pady=(5, 10), fill="x")

        self.msg_entry = ctk.CTkEntry(
            input_frame,
            placeholder_text="输入消息...",
            height=40,
            font=ctk.CTkFont(size=14),
        )
        self.msg_entry.pack(side="left", expand=True, fill="x", padx=(0, 5))
        self.msg_entry.bind("<Return>", lambda e: self._send_text())

        self.image_btn = ctk.CTkButton(
            input_frame,
            text="🖼 图片",
            width=70,
            height=40,
            font=ctk.CTkFont(size=13),
            fg_color="#6c5ce7",
            hover_color="#5a4bd1",
            command=self._send_image,
        )
        self.image_btn.pack(side="left", padx=(0, 5))

        self.send_btn = ctk.CTkButton(
            input_frame,
            text="发送",
            width=70,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._send_text,
        )
        self.send_btn.pack(side="left")

    def _connect_to_server(self, host, port):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect((host, port))
        self.sock.settimeout(None)

    def _on_login(self):
        nickname = self.nickname_entry.get().strip()
        password = self.password_entry.get().strip()
        host = self.host_entry.get().strip()
        port_str = self.port_entry.get().strip()

        if not nickname:
            self.login_status.configure(text="请输入昵称")
            return
        if not password:
            self.login_status.configure(text="请输入密码")
            return
        if not host:
            self.login_status.configure(text="请输入服务器地址")
            return

        try:
            port = int(port_str)
        except ValueError:
            self.login_status.configure(text="端口格式不正确")
            return

        self._set_login_busy("登录中...")
        self.app.update()

        try:
            self._connect_to_server(host, port)
            self._send_message({"type": "login", "nickname": nickname, "password": password})

            response = self._recv_message()
            if response is None:
                self._set_login_error("连接失败：未收到服务器响应")
                return

            if response.get("type") == "login_fail":
                reason = response.get("reason", "登录失败")
                self._set_login_error(reason)
                return

            self.nickname = nickname
            self.connected = True
            self.current_chat = None
            self.chat_history[None] = []

            self._build_chat_ui()

            history_response = self._recv_message()
            if history_response and history_response.get("type") == "history":
                self._handle_history(history_response["messages"])

            self._display_chat_history()

            self.receive_thread = threading.Thread(
                target=self._receive_loop, daemon=True
            )
            self.receive_thread.start()

        except socket.timeout:
            self._set_login_error("连接超时，请检查服务器地址")
        except ConnectionRefusedError:
            self._set_login_error("连接被拒绝，请确认服务器已启动")
        except Exception as e:
            self._set_login_error(f"连接失败：{e}")

    def _on_register(self):
        nickname = self.nickname_entry.get().strip()
        password = self.password_entry.get().strip()
        host = self.host_entry.get().strip()
        port_str = self.port_entry.get().strip()

        if not nickname:
            self.login_status.configure(text="请输入昵称")
            return
        if not password:
            self.login_status.configure(text="请输入密码")
            return
        if len(password) < 4:
            self.login_status.configure(text="密码长度不能少于4位")
            return
        if not host:
            self.login_status.configure(text="请输入服务器地址")
            return

        try:
            port = int(port_str)
        except ValueError:
            self.login_status.configure(text="端口格式不正确")
            return

        self._set_login_busy("注册中...")
        self.app.update()

        try:
            self._connect_to_server(host, port)
            self._send_message({"type": "register", "nickname": nickname, "password": password})

            response = self._recv_message()
            if response is None:
                self._set_login_error("连接失败：未收到服务器响应")
                return

            if response.get("type") == "register_fail":
                reason = response.get("reason", "注册失败")
                self._set_login_error(reason)
                return

            self.login_status.configure(
                text="注册成功！请点击登录按钮登录", text_color="#2ecc71"
            )
            self._set_login_idle()

        except socket.timeout:
            self._set_login_error("连接超时，请检查服务器地址")
        except ConnectionRefusedError:
            self._set_login_error("连接被拒绝，请确认服务器已启动")
        except Exception as e:
            self._set_login_error(f"注册失败：{e}")

    def _set_login_busy(self, text):
        self.login_btn.configure(state="disabled", text="请稍候...")
        self.register_btn.configure(state="disabled")
        self.login_status.configure(text=text, text_color="yellow")

    def _set_login_error(self, text):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
        self.login_btn.configure(state="normal", text="登  录")
        self.register_btn.configure(state="normal")
        self.login_status.configure(text=text, text_color="red")

    def _set_login_idle(self):
        self.login_btn.configure(state="normal", text="登  录")
        self.register_btn.configure(state="normal")
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def _handle_history(self, messages):
        if not messages:
            return

        self._append_system_message(None, "--- 以下是历史消息 ---")

        for msg in messages:
            msg_type = msg.get("type")
            if msg_type == "broadcast":
                self._append_chat_message(
                    None, msg.get("from", ""), msg.get("content", ""),
                    msg.get("timestamp", ""), is_history=True
                )
            elif msg_type == "private":
                other = msg.get("from", "") if msg.get("from") != self.nickname else msg.get("to", "")
                self._append_chat_message(
                    other, msg.get("from", ""), msg.get("content", ""),
                    msg.get("timestamp", ""), is_history=True
                )
            elif msg_type == "image":
                target = msg.get("to")
                if target:
                    other = msg.get("from", "") if msg.get("from") != self.nickname else target
                else:
                    other = None
                self._append_image_message(
                    other, msg.get("from", ""), msg.get("data", ""),
                    msg.get("filename", "image.png"), msg.get("timestamp", ""),
                    is_history=True
                )

        self._append_system_message(None, "--- 历史消息结束 ---")

    def _receive_loop(self):
        while self.connected:
            try:
                msg = self._recv_message()
                if msg is None:
                    if self.connected:
                        self.app.after(0, self._on_disconnected)
                    break
                self.app.after(0, self._handle_message, msg)
            except Exception:
                if self.connected:
                    self.app.after(0, self._on_disconnected)
                break

    def _handle_message(self, msg):
        msg_type = msg.get("type")

        if msg_type == "user_list":
            self._update_user_list(msg["users"])

        elif msg_type == "user_join":
            nickname = msg["nickname"]
            if nickname != self.nickname:
                self._append_system_message(None, f"'{nickname}' 加入了聊天室")
                if nickname not in self.online_users:
                    self.online_users.append(nickname)

        elif msg_type == "user_leave":
            nickname = msg["nickname"]
            self._append_system_message(None, f"'{nickname}' 离开了聊天室")
            if nickname in self.online_users:
                self.online_users.remove(nickname)
            self._update_user_list_buttons()

        elif msg_type == "broadcast":
            self._append_chat_message(
                None, msg["from"], msg.get("content", ""), msg.get("timestamp", "")
            )

        elif msg_type == "private":
            other = (
                msg["from"] if msg["from"] != self.nickname else msg.get("to", "")
            )
            self._append_chat_message(
                other, msg["from"], msg.get("content", ""), msg.get("timestamp", "")
            )

        elif msg_type == "image":
            target = msg.get("to")
            if target:
                other = (
                    msg["from"] if msg["from"] != self.nickname else target
                )
            else:
                other = None

            self._append_image_message(
                other,
                msg["from"],
                msg.get("data", ""),
                msg.get("filename", "image.png"),
                msg.get("timestamp", ""),
            )

    def _append_chat_message(self, chat_key, sender, content, timestamp, is_history=False):
        if chat_key not in self.chat_history:
            self.chat_history[chat_key] = []

        is_self = sender == self.nickname
        display_name = "我" if is_self else sender

        entry = {
            "type": "text",
            "sender": sender,
            "display_name": display_name,
            "content": content,
            "timestamp": timestamp,
            "is_self": is_self,
            "is_history": is_history,
        }
        self.chat_history[chat_key].append(entry)

        if self.current_chat == chat_key:
            self._render_message(entry)

    def _append_image_message(self, chat_key, sender, data_b64, filename, timestamp, is_history=False):
        if chat_key not in self.chat_history:
            self.chat_history[chat_key] = []

        is_self = sender == self.nickname
        display_name = "我" if is_self else sender

        entry = {
            "type": "image",
            "sender": sender,
            "display_name": display_name,
            "data": data_b64,
            "filename": filename,
            "timestamp": timestamp,
            "is_self": is_self,
            "is_history": is_history,
        }
        self.chat_history[chat_key].append(entry)

        if self.current_chat == chat_key:
            self._render_message(entry)

    def _append_system_message(self, chat_key, text):
        if chat_key not in self.chat_history:
            self.chat_history[chat_key] = []

        entry = {"type": "system", "content": text}
        self.chat_history[chat_key].append(entry)

        if self.current_chat == chat_key:
            self._render_system_msg(text)

    def _render_message(self, entry):
        frame = ctk.CTkFrame(self.messages_frame, fg_color="transparent")
        frame.pack(fill="x", pady=3, padx=5)

        is_history = entry.get("is_history", False)

        if entry["type"] == "text":
            if entry["is_self"]:
                bubble_fg = "#0a6a75" if is_history else "#0a7e8c"
                bubble_frame = ctk.CTkFrame(frame, fg_color=bubble_fg, corner_radius=12)
                bubble_frame.pack(anchor="e", padx=(50, 0))
                time_str = entry["timestamp"]
                if is_history:
                    time_str = f"[历史] {time_str}"
                header = ctk.CTkLabel(
                    bubble_frame,
                    text=f"{entry['display_name']}  {time_str}",
                    font=ctk.CTkFont(size=11),
                    text_color="#a0e8ef" if not is_history else "#7bc4ca",
                    anchor="e",
                )
                header.pack(padx=10, pady=(6, 0), anchor="e")
                content_label = ctk.CTkLabel(
                    bubble_frame,
                    text=entry["content"],
                    font=ctk.CTkFont(size=14),
                    wraplength=400,
                    justify="left",
                    anchor="e",
                )
                content_label.pack(padx=10, pady=(2, 8), anchor="e")
            else:
                bubble_fg = "#283545" if is_history else "#2d3f50"
                bubble_frame = ctk.CTkFrame(frame, fg_color=bubble_fg, corner_radius=12)
                bubble_frame.pack(anchor="w", padx=(0, 50))
                time_str = entry["timestamp"]
                if is_history:
                    time_str = f"[历史] {time_str}"
                header = ctk.CTkLabel(
                    bubble_frame,
                    text=f"{entry['display_name']}  {time_str}",
                    font=ctk.CTkFont(size=11),
                    text_color="#8ab4f8" if not is_history else "#6d8cbf",
                    anchor="w",
                )
                header.pack(padx=10, pady=(6, 0), anchor="w")
                content_label = ctk.CTkLabel(
                    bubble_frame,
                    text=entry["content"],
                    font=ctk.CTkFont(size=14),
                    wraplength=400,
                    justify="left",
                    anchor="w",
                )
                content_label.pack(padx=10, pady=(2, 8), anchor="w")

        elif entry["type"] == "image":
            try:
                img_data = base64.b64decode(entry["data"])
                pil_image = Image.open(io.BytesIO(img_data))
                max_w, max_h = 300, 300
                pil_image.thumbnail((max_w, max_h), Image.LANCZOS)
                ctk_image = ctk.CTkImage(light_image=pil_image, dark_image=pil_image,
                                         size=pil_image.size)

                if entry["is_self"]:
                    bubble_fg = "#0a6a75" if is_history else "#0a7e8c"
                    bubble_frame = ctk.CTkFrame(frame, fg_color=bubble_fg, corner_radius=12)
                    bubble_frame.pack(anchor="e", padx=(50, 0))
                    time_str = entry["timestamp"]
                    if is_history:
                        time_str = f"[历史] {time_str}"
                    header = ctk.CTkLabel(
                        bubble_frame,
                        text=f"{entry['display_name']}  {time_str}",
                        font=ctk.CTkFont(size=11),
                        text_color="#a0e8ef" if not is_history else "#7bc4ca",
                        anchor="e",
                    )
                    header.pack(padx=10, pady=(6, 0), anchor="e")
                    img_label = ctk.CTkLabel(
                        bubble_frame, image=ctk_image, text=""
                    )
                    img_label.pack(padx=10, pady=(2, 8))
                    img_label._ref_image = ctk_image
                else:
                    bubble_fg = "#283545" if is_history else "#2d3f50"
                    bubble_frame = ctk.CTkFrame(frame, fg_color=bubble_fg, corner_radius=12)
                    bubble_frame.pack(anchor="w", padx=(0, 50))
                    time_str = entry["timestamp"]
                    if is_history:
                        time_str = f"[历史] {time_str}"
                    header = ctk.CTkLabel(
                        bubble_frame,
                        text=f"{entry['display_name']}  {time_str}",
                        font=ctk.CTkFont(size=11),
                        text_color="#8ab4f8" if not is_history else "#6d8cbf",
                        anchor="w",
                    )
                    header.pack(padx=10, pady=(6, 0), anchor="w")
                    img_label = ctk.CTkLabel(
                        bubble_frame, image=ctk_image, text=""
                    )
                    img_label.pack(padx=10, pady=(2, 8))
                    img_label._ref_image = ctk_image
            except Exception:
                error_label = ctk.CTkLabel(
                    frame,
                    text=f"[图片加载失败: {entry.get('filename', '')}]",
                    font=ctk.CTkFont(size=12),
                    text_color="red",
                )
                error_label.pack(anchor="w", padx=10)

        self.messages_frame._parent_canvas.yview_moveto(1.0)

    def _render_system_msg(self, text):
        label = ctk.CTkLabel(
            self.messages_frame,
            text=f"--- {text} ---",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        label.pack(pady=2)
        self.messages_frame._parent_canvas.yview_moveto(1.0)

    def _display_chat_history(self):
        for widget in self.messages_frame.winfo_children():
            widget.destroy()

        if self.current_chat in self.chat_history:
            for entry in self.chat_history[self.current_chat]:
                if entry["type"] == "system":
                    self._render_system_msg(entry["content"])
                else:
                    self._render_message(entry)

    def _switch_chat(self, chat_key):
        self.current_chat = chat_key
        if chat_key is None:
            self.chat_header.configure(text="📢 群聊")
        else:
            self.chat_header.configure(text=f"💬 私聊 - {chat_key}")

        if chat_key not in self.chat_history:
            self.chat_history[chat_key] = []

        self._display_chat_history()
        self._update_chat_button_styles()

    def _update_chat_button_styles(self):
        if hasattr(self, "group_btn"):
            if self.current_chat is None:
                self.group_btn.configure(fg_color="#1f6aa5")
            else:
                self.group_btn.configure(fg_color="#3a3a5c")

        for nickname, btn in self.user_buttons.items():
            if self.current_chat == nickname:
                btn.configure(fg_color="#1f6aa5")
            else:
                btn.configure(fg_color="#3a3a5c")

    def _update_user_list(self, users):
        self.online_users = [u for u in users if u != self.nickname]
        self._update_user_list_buttons()

    def _update_user_list_buttons(self):
        for widget in self.user_list_frame.winfo_children():
            widget.destroy()
        self.user_buttons.clear()

        for user in sorted(self.online_users):
            if user == self.nickname:
                continue
            btn = ctk.CTkButton(
                self.user_list_frame,
                text=f"💬 {user}",
                font=ctk.CTkFont(size=13),
                fg_color="#3a3a5c" if self.current_chat != user else "#1f6aa5",
                hover_color="#4a4a6c",
                anchor="w",
                command=lambda u=user: self._switch_chat(u),
            )
            btn.pack(pady=2, fill="x")
            self.user_buttons[user] = btn

    def _send_text(self):
        content = self.msg_entry.get().strip()
        if not content:
            return
        if not self.connected:
            return

        if self.current_chat is None:
            msg = {"type": "broadcast", "content": content}
        else:
            msg = {"type": "private", "to": self.current_chat, "content": content}

        try:
            self._send_message(msg)
            self.msg_entry.delete(0, "end")
        except Exception:
            self._on_disconnected()

    def _send_image(self):
        if not self.connected:
            return

        file_path = filedialog.askopenfilename(
            title="选择图片",
            filetypes=[
                ("图片文件", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"),
                ("所有文件", "*.*"),
            ],
        )
        if not file_path:
            return

        try:
            with open(file_path, "rb") as f:
                img_data = f.read()

            max_size = 5 * 1024 * 1024
            if len(img_data) > max_size:
                messagebox.showwarning("文件过大", "图片大小不能超过 5MB")
                return

            img_b64 = base64.b64encode(img_data).decode("utf-8")
            filename = os.path.basename(file_path)

            if self.current_chat is None:
                msg = {
                    "type": "image",
                    "to": None,
                    "data": img_b64,
                    "filename": filename,
                }
            else:
                msg = {
                    "type": "image",
                    "to": self.current_chat,
                    "data": img_b64,
                    "filename": filename,
                }

            self._send_message(msg)
        except Exception as e:
            messagebox.showerror("发送失败", f"图片发送失败: {e}")

    def _on_disconnected(self):
        self.connected = False
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

        messagebox.showwarning("连接断开", "与服务器的连接已断开")
        self.app.destroy()

    def _on_close(self):
        self.connected = False
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
        self.app.destroy()

    def _send_message(self, message):
        data = json.dumps(message, ensure_ascii=False).encode("utf-8")
        length = struct.pack("!I", len(data))
        self.sock.sendall(length + data)

    def _recv_message(self):
        raw_length = self._recv_exact(4)
        if raw_length is None:
            return None
        length = struct.unpack("!I", raw_length)[0]
        if length > 20 * 1024 * 1024:
            return None
        raw_data = self._recv_exact(length)
        if raw_data is None:
            return None
        return json.loads(raw_data.decode("utf-8"))

    def _recv_exact(self, n):
        data = bytearray()
        while len(data) < n:
            try:
                packet = self.sock.recv(n - len(data))
                if not packet:
                    return None
                data.extend(packet)
            except Exception:
                return None
        return bytes(data)

    def run(self):
        self.app.mainloop()


if __name__ == "__main__":
    client = ChatClient()
    client.run()
