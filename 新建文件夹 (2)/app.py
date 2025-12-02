from flask import Flask, render_template, jsonify, request, session, redirect, url_for, Response
from flask_socketio import SocketIO, emit, join_room, leave_room
import json
import os
from datetime import datetime
import random
import requests
import time
import json
from threading import Thread

app = Flask(__name__)
app.config['SECRET_KEY'] = 'oodaip_secret_key'
socketio = SocketIO(app, cors_allowed_origins="*")

# 加载配置
import os
# 使用绝对路径读取配置文件
config_path = os.path.join(os.path.dirname(__file__), 'config.json')
with open(config_path, 'r', encoding='utf-8') as f:
    config = json.load(f)

# AI配置信息
AI_API_KEY = "sk-ygjwqcnexngzqecnqmbdkmimghatfkspmyoufivpkgknjmdq"
AI_MODEL_NAME = "Qwen/Qwen2.5-7B-Instruct"
AI_API_BASE_URL = "https://api.siliconflow.cn/v1/"

# 成小理AI助手配置
XIAOLI_NAME = "成小理"
XIAOLI_AVATAR_COLOR = "blue"

# 存储AI对话历史
ai_conversations = {}

# 存储在线用户信息
online_users = {}
# 存储房间信息
rooms = {
    "欢乐派对": {"description": "大家一起来聊天吧！", "members": set()},
    "游戏开黑": {"description": "今晚8点，不见不散", "members": set()},
    "学习交流": {"description": "前端技术讨论群", "members": set()},
    "美食分享": {"description": "分享你的拿手好菜", "members": set()}
}

# 生成随机头像颜色
avatar_colors = ['primary', 'secondary', 'accent', 'blue', 'green', 'pink', 'amber', 'purple']

# 调用SiliconFlow API获取AI回复
def get_ai_response(prompt, room_id):
    headers = {
        "Authorization": f"Bearer {AI_API_KEY}",
        "Content-Type": "application/json"
    }
    
    # 初始化或获取对话历史
    if room_id not in ai_conversations:
        ai_conversations[room_id] = [
            {"role": "system", "content": "你是成小理，一个友好的AI助手。请使用中文回复用户的问题。"}
        ]
    
    # 添加用户消息到历史
    ai_conversations[room_id].append({"role": "user", "content": prompt})
    
    # 限制历史记录长度，避免过长
    if len(ai_conversations[room_id]) > 10:
        ai_conversations[room_id] = ai_conversations[room_id][-10:]
    
    data = {
        "model": AI_MODEL_NAME,
        "messages": ai_conversations[room_id],
        "stream": True,
        "max_tokens": 512,
        "temperature": 0.7
    }
    
    try:
        response = requests.post(
            f"{AI_API_BASE_URL}chat/completions",
            headers=headers,
            json=data,
            stream=True
        )
        
        # 检查响应状态
        if response.status_code != 200:
            print(f"AI API错误: {response.status_code} - {response.text}")
            return "抱歉，我暂时无法响应。请稍后再试。"
        
        # 处理流式响应
        full_response = ""
        for chunk in response.iter_lines():
            if chunk:
                # 去除data: 前缀
                chunk_str = chunk.decode('utf-8').strip()
                if chunk_str.startswith('data:'):
                    chunk_str = chunk_str[5:].strip()
                    
                    # 检查是否为结束标志
                    if chunk_str == '[DONE]':
                        break
                    
                    # 解析JSON
                    try:
                        chunk_data = json.loads(chunk_str)
                        if 'choices' in chunk_data and len(chunk_data['choices']) > 0:
                            delta = chunk_data['choices'][0].get('delta', {})
                            if 'content' in delta:
                                content = delta['content']
                                full_response += content
                                # 每次接收到新内容就yield
                                yield content
                    except json.JSONDecodeError as e:
                        print(f"解析JSON错误: {e}")
        
        # 保存AI回复到历史
        ai_conversations[room_id].append({"role": "assistant", "content": full_response})
        
    except Exception as e:
        print(f"AI调用异常: {e}")
        yield "抱歉，我暂时无法响应。请稍后再试。"

@app.route('/')
def index():
    if 'nickname' in session:
        return render_template('chat.html', nickname=session['nickname'])
    return redirect(url_for('login'))

@app.route('/login')
def login():
    return render_template('login.html', servers=config['servers'])

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.json
    nickname = data.get('nickname', '').strip()
    password = data.get('password', '')
    server_id = data.get('server', '')
    
    # 验证输入
    if not nickname or not password or not server_id:
        return jsonify({"success": False, "message": "请填写所有必填字段"})
    
    # 验证密码
    if password != config['fixed_password']:
        return jsonify({"success": False, "message": "密码错误"})
    
    # 验证服务器
    server = next((s for s in config['servers'] if s['id'] == server_id), None)
    if not server:
        return jsonify({"success": False, "message": "无效的服务器选择"})
    
    # 保存会话信息
    session['nickname'] = nickname
    session['server_id'] = server_id
    session['avatar_color'] = random.choice(avatar_colors)
    
    return jsonify({
        "success": True,
        "message": "登录成功",
        "nickname": nickname,
        "avatar_color": session['avatar_color']
    })

@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.clear()
    return jsonify({"success": True, "message": "登出成功"})

@app.route('/api/rooms')
def get_rooms():
    # 返回房间列表，包含在线人数
    room_list = []
    for room_name, room_info in rooms.items():
        room_list.append({
            "name": room_name,
            "description": room_info["description"],
            "member_count": len(room_info["members"])
        })
    return jsonify(room_list)

@socketio.on('connect')
def handle_connect():
    if 'nickname' not in session:
        return False
    
    user_id = request.sid
    online_users[user_id] = {
        "nickname": session['nickname'],
        "avatar_color": session['avatar_color'],
        "current_room": None,
        "joined_at": datetime.now().strftime("%H:%M")
    }
    
    print(f"用户 {session['nickname']} 连接，ID: {user_id}")
    
    # 发送连接成功消息
    emit('connect_success', {
        "nickname": session['nickname'],
        "message": "连接成功"
    })

@socketio.on('disconnect')
def handle_disconnect():
    user_id = request.sid
    if user_id in online_users:
        user_info = online_users[user_id]
        nickname = user_info["nickname"]
        current_room = user_info["current_room"]
        
        # 如果用户在房间内，离开房间
        if current_room and current_room in rooms:
            leave_room(current_room)
            rooms[current_room]["members"].discard(user_id)
            # 通知房间内其他用户
            emit('user_left', {
                "nickname": nickname,
                "room": current_room,
                "member_count": len(rooms[current_room]["members"])
            }, room=current_room)
        
        del online_users[user_id]
        print(f"用户 {nickname} 断开连接")

@socketio.on('join_room')
def handle_join_room(data):
    print("=== 收到join_room事件调用 ====")
    print(f"接收到的数据: {data}")
    
    user_id = request.sid
    if user_id not in online_users:
        print(f"警告: 用户会话ID {user_id} 未找到在线用户信息")
        return
    
    user_info = online_users[user_id]
    user_nickname = user_info.get('nickname', '未知用户')
    user_avatar_color = user_info.get('avatar_color', 'primary')
    print(f"用户信息: 昵称={user_nickname}, 头像颜色={user_avatar_color}")
    
    room_name = data.get('room_name')
    if not room_name:
        print("错误: 房间名称不存在")
        return
    
    print(f"尝试加入房间: {room_name}")
    
    # 检查房间是否存在
    if room_name not in rooms:
        print(f"房间 {room_name} 不存在，创建新房间")
        rooms[room_name] = {'description': '', 'members': set()}
    
    # 先离开之前的房间
    if 'current_room' in user_info:
        old_room = user_info['current_room']
        print(f"用户当前在房间: {old_room}，正在离开")
        if old_room in rooms and user_id in rooms[old_room]['members']:
            rooms[old_room]['members'].remove(user_id)
            # 通知旧房间的其他成员
            member_count = len(rooms[old_room]['members'])
            socketio.emit('user_left', {
                'room': old_room,
                'nickname': user_nickname,
                'member_count': member_count
            }, room=old_room)
            print(f"已离开房间 {old_room}，当前成员数: {member_count}")
    
    # 加入新房间
    print(f"将用户 {user_nickname} 添加到房间 {room_name}")
    rooms[room_name]['members'].add(user_id)
    
    # 更新用户当前房间
    user_info['current_room'] = room_name
    
    # 加入Socket.IO房间
    print(f"将Socket.IO会话 {user_id} 加入房间 {room_name}")
    join_room(room_name)
    
    # 构建成员列表
    print("开始构建成员列表...")
    members_list = []
    for member_sid in rooms[room_name]['members']:
        if member_sid in online_users:
            member_info = online_users[member_sid]
            member_data = {
                'nickname': member_info.get('nickname', '未知用户'),
                'avatar_color': member_info.get('avatar_color', 'primary'),
                'is_admin': member_info.get('is_admin', False),
                'status': '在线'
            }
            members_list.append(member_data)
            print(f"添加成员: {member_data}")
    
    member_count = len(members_list)
    print(f"房间 {room_name} 成员列表构建完成，共 {member_count} 名成员")
    
    # 发送加入成功消息给当前用户
    print(f"向用户 {user_nickname} 发送join_room_success事件")
    emit('join_room_success', {
        'message': f'成功加入房间 {room_name}',
        'room_name': room_name
    })
    
    # 向房间内其他用户发送新用户加入消息
    print(f"向房间 {room_name} 内其他用户发送user_joined事件")
    emit('user_joined', {
        'room': room_name,
        'nickname': user_nickname,
        'member_count': member_count
    }, room=room_name, skip_sid=user_id)
    
    # 发送房间成员列表给当前用户
    print(f"向用户 {user_nickname} 发送room_members事件，包含 {member_count} 名成员")
    emit('room_members', {
        'members': members_list
    })
    
    # 同时向房间内所有成员发送更新后的成员列表
    print(f"向房间 {room_name} 内所有成员发送room_members事件，更新成员列表")
    socketio.emit('room_members', {
        'members': members_list
    }, room=room_name)
    
    # 发送系统消息
    system_message = {
        "type": "system",
        "content": f"用户 {user_nickname} 加入了房间",
        "time": datetime.now().strftime("%H:%M")
    }
    print(f"发送系统消息到房间 {room_name}: {system_message['content']}")
    emit('system_message', system_message, room=room_name)
    
    print("=== join_room事件处理完成 ====")


@socketio.on('leave_room')
def handle_leave_room(data):
    user_id = request.sid
    if user_id not in online_users:
        return
    
    room_name = data.get('room_name') or online_users[user_id]["current_room"]
    if not room_name or room_name not in rooms:
        return
    
    user_info = online_users[user_id]
    nickname = user_info["nickname"]
    
    # 离开房间
    leave_room(room_name)
    rooms[room_name]["members"].discard(user_id)
    user_info["current_room"] = None
    
    print(f"用户 {nickname} 离开房间 {room_name}")
    
    # 通知房间内其他用户
    emit('user_left', {
        "nickname": nickname,
        "room": room_name,
        "member_count": len(rooms[room_name]["members"])
    }, room=room_name)
    
    # 发送系统消息
    system_message = {
        "type": "system",
        "content": f"用户 {nickname} 离开了房间",
        "time": datetime.now().strftime("%H:%M")
    }
    emit('system_message', system_message, room=room_name)

# SSE端点，用于流式发送AI回复
@app.route('/ai_chat_stream')
def ai_chat_stream():
    prompt = request.args.get('prompt', '')
    room_id = request.args.get('room', '')
    
    def generate():
        # 清理prompt中的@成小理标记
        clean_prompt = prompt.replace('@成小理', '').strip()
        
        # 获取AI响应并流式发送
        response_chunks = get_ai_response(clean_prompt, room_id)
        for chunk in response_chunks:
            # 使用data: 格式发送SSE
            yield f"data: {json.dumps({'content': chunk})}\n\n"
            # 小延迟，避免发送过快
            time.sleep(0.01)
        
        # 发送结束标志
        yield "data: {\"done\": true}\n\n"
    
    return Response(generate(), content_type='text/event-stream')

@socketio.on('send_message')
def handle_send_message(data):
    user_id = request.sid
    if user_id not in online_users:
        return
    
    user_info = online_users[user_id]
    nickname = user_info["nickname"]
    room_name = user_info["current_room"]
    
    if not room_name or room_name not in rooms:
        return
    
    message_content = data.get('content', '').strip()
    if not message_content:
        return
    
    # 处理@成小理的特殊命令
    if '@成小理' in message_content or '@chengxiaoli' in message_content:
        # 先发送AI正在输入的消息
        ai_message_id = f'ai_msg_{datetime.now().timestamp()}'
        emit('receive_message', {
            'sender': XIAOLI_NAME,
            'content': '',  # 初始为空
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'avatar_color': XIAOLI_AVATAR_COLOR,
            'is_ai': True,
            'is_typing': True,
            'message_id': ai_message_id
        }, room=room_name)
        
        # 通知发送者前端开始从SSE获取AI回复
        emit('start_ai_stream', {
            'prompt': message_content,
            'room': room_name,
            'message_id': ai_message_id
        }, room=user_id)
        
        # 广播用户发送的原始消息
        message = {
            "type": "message",
            "sender": nickname,
            "sender_id": user_id,
            "avatar_color": user_info["avatar_color"],
            "content": message_content,
            "time": datetime.now().strftime("%H:%M")
        }
        emit('new_message', message, room=room_name)
        return
    
    # 处理@电影特殊命令
    if message_content.startswith('@电影'):
        # 从前端接收is_movie_message和movie_url参数
        is_movie_message = data.get('is_movie_message', False)
        movie_url = data.get('movie_url', '')
        
        # 创建电影消息对象，包含特殊标记和URL
        message = {
            "type": "message",
            "sender": nickname,
            "sender_id": user_id,
            "avatar_color": user_info["avatar_color"],
            "content": message_content,
            "time": datetime.now().strftime("%H:%M"),
            "is_movie_message": is_movie_message,
            "movie_url": movie_url
        }
        
        # 广播消息到房间
        emit('new_message', message, room=room_name)
        print(f"[{room_name}] {nickname}: {message_content} (电影消息)")
        return
    
    # 处理@天气特殊命令
    if message_content.startswith('@天气'):
        # 提取地址信息
        parts = message_content.split(' ', 1)
        if len(parts) > 1:
            location = parts[1].strip()
            
            try:
                # 由于没有真实的API Key，使用模拟数据展示天气信息
                # 实际使用时应该集成真实的天气API
                import random
                
                # 模拟不同城市的天气数据
                weather_conditions = ['晴', '多云', '阴', '小雨', '中雨', '大雨', '雷阵雨']
                weather_desc = random.choice(weather_conditions)
                temperature = random.randint(15, 35)
                humidity = random.randint(40, 90)
                wind_speed = round(random.uniform(1, 8), 1)
                
                # 格式化天气信息
                weather_info = f"{location} 今天天气：{weather_desc}，温度 {temperature}°C，湿度 {humidity}%，风速 {wind_speed}m/s"
                city_name = location
                    
            except Exception as e:
                print(f"获取天气信息出错: {str(e)}")
                # 备用天气信息（模拟数据），防止API调用失败
                weather_info = f"{location} 今天天气：晴，温度 25°C，湿度 60%，风速 2m/s"
                
            # 发送天气信息
            weather_message = {
                "type": "weather",
                "sender": "系统",
                "content": weather_info,
                "time": datetime.now().strftime("%H:%M"),
                "is_weather_message": True
            }
            emit('new_message', weather_message, room=room_name)
            print(f"[{room_name}] 天气查询: {message_content} -> {weather_info}")
        else:
            # 提示用户输入正确的格式
            help_message = {
                "type": "system",
                "content": "请使用 '@天气 地点' 格式查询天气，例如：@天气 北京",
                "time": datetime.now().strftime("%H:%M")
            }
            emit('system_message', help_message, room=room_name)
        return
    
    # 处理@音乐特殊命令
    if message_content.startswith('@音乐'):
        # 提取歌曲名称
        parts = message_content.split(' ', 1)
        if len(parts) > 1:
            song_name = parts[1].strip()
            
            try:
                # 使用模拟数据来展示音乐搜索功能
                # 实际使用时应该集成真实的音乐API
                import random
                
                # 模拟音乐数据
                singers = ['周杰伦', '林俊杰', '陈奕迅', 'Taylor Swift', '薛之谦', '邓紫棋', '李荣浩', '王力宏']
                albums = ['热门单曲', '最新专辑', '经典回顾', '流行音乐精选']
                
                # 生成模拟音乐信息
                singer = random.choice(singers)
                album = random.choice(albums)
                
                # 模拟音乐播放链接 (实际应用中应替换为真实的音乐链接)
                # 这里使用音频元素支持的音频格式URL作为示例
                # 实际实现中可以使用音乐平台的嵌入链接或音频文件URL
                music_url = f"https://example.com/music/{song_name.replace(' ', '_')}"
                cover_url = f"https://example.com/covers/{random.randint(1, 100)}.jpg"
                
                # 构建音乐消息对象
                music_message = {
                    "type": "message",
                    "sender": nickname,
                    "sender_id": user_id,
                    "avatar_color": user_info["avatar_color"],
                    "content": message_content,
                    "time": datetime.now().strftime("%H:%M"),
                    "is_music_message": True,
                    "music_info": {
                        "song_name": song_name,
                        "singer": singer,
                        "album": album,
                        "music_url": music_url,
                        "cover_url": cover_url
                    }
                }
                
                # 广播音乐消息到房间
                emit('new_message', music_message, room=room_name)
                print(f"[{room_name}] 音乐搜索: {message_content} -> {song_name} - {singer}")
            except Exception as e:
                # 处理异常情况
                error_message = {
                    "type": "system",
                    "content": f"音乐搜索失败: {str(e)}",
                    "time": datetime.now().strftime("%H:%M")
                }
                emit('system_message', error_message, room=room_name)
        else:
            # 提示用户输入正确的格式
            help_message = {
                "type": "system",
                "content": "请使用 '@音乐 歌名' 格式搜索音乐，例如：@音乐 晴天",
                "time": datetime.now().strftime("%H:%M")
            }
            emit('system_message', help_message, room=room_name)
        return
    
    # 处理@新闻特殊命令
    if message_content.startswith('@新闻'):
        try:
            # 使用模拟数据来展示新闻功能
            # 实际使用时应该集成真实的新闻API
            import random
            
            # 模拟新闻数据
            news_titles = [
                "科技巨头发布新一代人工智能助手，性能提升30%",
                "国际气候会议达成重要协议，多国承诺减排目标",
                "医学研究突破：新型药物可有效治疗多种癌症",
                "体育赛事：国家队勇夺金牌，创造历史最佳成绩",
                "经济数据向好：第三季度GDP增长超预期",
                "教育改革新政策出台，强调素质教育重要性",
                "新能源汽车销量创新高，市场份额持续增长",
                "文化活动丰富多彩，传统节日焕发新活力"
            ]
            
            news_sources = ['新华社', '人民日报', '中央电视台', '中国日报', '环球时报']
            news_contents = [
                "据最新消息，该事件已引起广泛关注，相关部门正在积极处理中。专家表示，这将对行业发展产生深远影响。",
                "详细报道显示，多方努力下，问题得到有效解决。市民对此表示满意，期待未来更好的发展。",
                "经过深入调查，真相终于浮出水面。这一发现为后续工作提供了重要参考。",
                "随着技术不断进步，相关领域迎来新的发展机遇。业内人士纷纷看好未来前景。",
                "在各方共同努力下，项目取得阶段性成果。下一步将继续推进相关工作。"
            ]
            
            # 生成3-5条随机新闻
            news_count = random.randint(3, 5)
            news_list = []
            
            # 确保不重复选择新闻标题
            selected_titles = random.sample(news_titles, min(news_count, len(news_titles)))
            
            for title in selected_titles:
                news = {
                    "title": title,
                    "source": random.choice(news_sources),
                    "content": random.choice(news_contents),
                    "publish_time": f"今天 {random.randint(8, 20)}:{random.randint(0, 59):02d}",
                    "image_url": f"https://example.com/news_images/{random.randint(1, 100)}.jpg"
                }
                news_list.append(news)
            
            # 构建新闻消息对象
            news_message = {
                "type": "message",
                "sender": "系统",
                "content": "今日新闻摘要",
                "time": datetime.now().strftime("%H:%M"),
                "is_news_message": True,
                "news_list": news_list
            }
            
            # 广播新闻消息到房间
            emit('new_message', news_message, room=room_name)
            print(f"[{room_name}] 新闻查询: {message_content} -> 返回 {len(news_list)} 条新闻")
        except Exception as e:
            # 处理异常情况
            error_message = {
                "type": "system",
                "content": f"获取新闻失败: {str(e)}",
                "time": datetime.now().strftime("%H:%M")
            }
            emit('system_message', error_message, room=room_name)
        return
    
    # 处理其他特殊命令（预留接口）
    if message_content.startswith('@'):
        # 解析其他@命令，排除已经处理的@电影、@天气、@音乐和@新闻命令
        if '@小视频' in message_content:
            # 预留接口，返回提示信息
            system_message = {
                "type": "system",
                "content": f"功能正在建设中，敬请期待！",
                "time": datetime.now().strftime("%H:%M")
            }
            emit('system_message', system_message, room=room_name)
            return
    
    # 创建普通消息对象
    message = {
        "type": "message",
        "sender": nickname,
        "sender_id": user_id,
        "avatar_color": user_info["avatar_color"],
        "content": message_content,
        "time": datetime.now().strftime("%H:%M")
    }
    
    # 广播消息到房间
    emit('new_message', message, room=room_name)
    print(f"[{room_name}] {nickname}: {message_content}")

@socketio.on('typing')
def handle_typing(data):
    user_id = request.sid
    if user_id not in online_users:
        return
    
    user_info = online_users[user_id]
    nickname = user_info["nickname"]
    room_name = user_info["current_room"]
    
    if not room_name or room_name not in rooms:
        return
    
    # 广播输入状态到房间
    emit('user_typing', {
        "nickname": nickname,
        "typing": data.get('typing', False)
    }, room=room_name, skip_sid=user_id)

@socketio.on('get_room_members')
def handle_get_room_members(data):
    print("=== 收到get_room_members事件调用 ===")
    print(f"接收到的数据: {data}")
    
    sid = request.sid
    room_name = data.get('room_name')
    
    print(f"用户 {sid} 请求获取房间 {room_name} 的成员列表")
    
    # 验证房间是否存在
    if room_name not in rooms:
        print(f"错误: 房间 {room_name} 不存在")
        emit('error', {'message': f'房间 {room_name} 不存在'})
        return
    
    # 验证用户是否在该房间内
    if sid not in rooms[room_name]['members']:
        print(f"警告: 用户 {sid} 不在房间 {room_name} 内")
        emit('error', {'message': '您不在该房间内'})
        return
    
    # 构建成员列表
    print("开始构建成员列表...")
    members_list = []
    for member_sid in rooms[room_name]['members']:
        if member_sid in online_users:
            member_info = online_users[member_sid]
            member_data = {
                'nickname': member_info.get('nickname', '未知用户'),
                'avatar_color': member_info.get('avatar_color', 'primary'),
                'is_admin': member_info.get('is_admin', False),
                'status': '在线'
            }
            members_list.append(member_data)
            print(f"添加成员: {member_data}")
        else:
            print(f"警告: 房间成员 {member_sid} 不在在线用户列表中")
    
    member_count = len(members_list)
    print(f"房间 {room_name} 成员列表构建完成，共 {member_count} 名成员")
    
    # 发送成员列表
    print(f"向用户 {sid} 发送room_members事件")
    emit('room_members', {
        'members': members_list
    })
    
    print("=== get_room_members事件处理完成 ===")

@socketio.on('create_room')
def handle_create_room(data):
    room_name = data.get('room_name', '').strip()
    room_description = data.get('room_description', '').strip()
    
    if not room_name:
        emit('create_room_result', {
            "success": False,
            "message": "房间名称不能为空"
        })
        return
    
    if room_name in rooms:
        emit('create_room_result', {
            "success": False,
            "message": "房间名称已存在"
        })
        return
    
    # 创建新房间
    rooms[room_name] = {
        "description": room_description or "无描述",
        "members": set()
    }
    
    print(f"创建新房间: {room_name}")
    
    emit('create_room_result', {
        "success": True,
        "message": "房间创建成功",
        "room": {
            "name": room_name,
            "description": rooms[room_name]["description"],
            "member_count": 0
        }
    })
    
    # 广播新房间创建消息
    socketio.emit('new_room_created', {
        "name": room_name,
        "description": rooms[room_name]["description"],
        "member_count": 0
    })

if __name__ == '__main__':
    # 运行应用，绑定到localhost以确保可访问性
    print("服务器启动中...")
    print("将在 http://localhost:5000/ 上运行")
    socketio.run(app, host='localhost', port=5000, debug=False)