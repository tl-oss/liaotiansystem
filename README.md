# 多人聊天室系统

基于 Python 的多人聊天室，包含服务器端和带图形界面的客户端，支持群聊、私聊、发送图片。

## 功能特性

- 用户注册与登录系统（SQLite 存储账号密码，PBKDF2 密码哈希）
- 重复昵称检测、密码验证
- 在线用户列表实时更新
- 群聊广播消息
- 选择用户私聊
- 发送文字和图片（图片在聊天窗口内展示）
- 消息历史记录（SQLite 存储），新用户登录后可查看最近 10 条历史消息
- 用户异常退出自动清理状态

## 项目结构

```
多人聊天系统/
├── venv/              # Python 虚拟环境
├── server.py          # 服务器端
├── client.py          # 客户端（CustomTkinter GUI）
├── requirements.txt   # Python 依赖
└── README.md          # 说明文档
```

运行后会自动生成 `chatroom.db`（SQLite 数据库文件）。

## 环境要求

- Python 3.8 及以上
- Windows / macOS / Linux

## 安装与运行

### 1. 创建虚拟环境

```bash
# 进入项目目录
cd 多人聊天系统

# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Windows:
venv\Scripts\activate
# macOS / Linux:
# source venv/bin/activate
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 启动服务器

```bash
python server.py
```

服务器默认监听 `0.0.0.0:9999`，启动后会显示：

```
[数据库] 初始化完成
[服务器] 已启动，监听 0.0.0.0:9999
```

### 4. 启动客户端

新开一个终端（同样需要激活虚拟环境），运行：

```bash
python client.py
```

可以启动多个客户端模拟多人聊天。

## 使用说明

1. **注册账号**：输入昵称和密码（至少 4 位），点击"注册"按钮
2. **登录**：输入已注册的昵称和密码，点击"登录"按钮
3. **查看历史消息**：登录成功后，群聊窗口会自动展示最近 10 条历史消息
4. **群聊**：点击左侧"📢 群聊"，在底部输入消息发送，所有人可见
5. **私聊**：点击左侧在线用户列表中的某个用户，发送的消息仅双方可见
6. **发图片**：点击"🖼 图片"按钮，选择本地图片文件发送（最大 5MB）
7. **退出**：直接关闭窗口即可，服务器会自动更新在线状态

## 数据库结构

**users 表**：存储用户账号信息
- `id` - 主键
- `nickname` - 昵称（唯一）
- `password_hash` - 密码哈希（PBKDF2 + HMAC-SHA256）
- `salt` - 密码盐值
- `created_at` - 创建时间

**messages 表**：存储所有聊天消息
- `id` - 主键
- `msg_type` - 消息类型（broadcast/private/image）
- `sender` - 发送者
- `target` - 接收者（NULL 表示群聊）
- `content` - 文本消息内容
- `image_data` - 图片 base64 数据
- `filename` - 图片文件名
- `timestamp` - 发送时间
- `created_at` - 入库时间

## 通信协议

基于 TCP + JSON，4 字节大端长度前缀做消息帧：

| 消息类型 | 方向 | 说明 |
|---------|------|------|
| register | 客户端→服务器 | 注册请求 |
| register_ok / register_fail | 服务器→客户端 | 注册结果 |
| login | 客户端→服务器 | 登录请求 |
| login_ok / login_fail | 服务器→客户端 | 登录结果 |
| history | 服务器→客户端 | 最近 10 条历史消息 |
| user_list | 服务器→客户端 | 在线用户列表 |
| broadcast | 双向 | 群聊消息 |
| private | 双向 | 私聊消息 |
| image | 双向 | 图片消息（base64 编码） |
| user_join / user_leave | 服务器→客户端 | 用户上/下线通知 |
