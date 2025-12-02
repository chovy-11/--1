# OODaiP聊天室

一个基于Flask和WebSocket的在线聊天室应用，支持多人群聊、房间管理、实时消息等功能。

## 功能特点

- 登录系统：支持输入昵称、密码（固定密码：123456）、选择服务器
- 多人群聊：支持在不同房间中进行聊天
- 实时消息：基于WebSocket的实时消息推送
- 消息功能：支持文本消息、emoji表情
- 房间管理：支持创建新房间、切换房间
- 成员列表：显示房间在线成员
- 响应式设计：适配桌面端和移动端

## 技术栈

- 后端：Python 3 + Flask + Flask-SocketIO
- 前端：HTML5 + CSS3 + JavaScript + Tailwind CSS
- WebSocket：Socket.IO

## 项目结构

```
oodaip_chatroom/
├── app.py               # 主应用文件
├── config.json          # 配置文件
├── requirements.txt     # 依赖包列表
├── README.md            # 项目说明
├── static/              # 静态文件
│   ├── css/             # CSS文件
│   ├── js/              # JavaScript文件
│   │   └── jquery-3.7.1.min.js  # jQuery库
│   └── images/          # 图片资源
└── templates/           # HTML模板
    ├── login.html       # 登录页面
    └── chat.html        # 聊天页面
```

## 安装和运行

### 1. 创建虚拟环境

```bash
python -m venv venv
```

### 2. 激活虚拟环境

Windows:
```bash
venv\Scripts\activate
```

macOS/Linux:
```bash
source venv/bin/activate
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

### 4. 运行应用

```bash
python app.py
```

### 5. 访问应用

打开浏览器，访问 http://localhost:5000

## 配置说明

配置文件 `config.json` 包含以下配置项：

- `servers`: 服务器列表，包含id、名称和WebSocket URL
- `fixed_password`: 固定登录密码
- `debug`: 是否开启调试模式

## 注意事项

1. 目前密码为固定密码：123456
2. @功能（如@成小理、@音乐一下等）目前只显示提示信息，功能正在建设中
3. 历史记录查看功能正在建设中
4. 图片、文件上传等功能正在开发中

## License

MIT