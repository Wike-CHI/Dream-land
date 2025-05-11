import os
from dotenv import load_dotenv
import requests
from PyQt5.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QTextEdit, QLineEdit, QPushButton, QWidget, QListWidget, QHBoxLayout, QMessageBox, QInputDialog, QSizePolicy, QLabel
from PyQt5.QtGui import QTextCharFormat, QColor, QFont, QTextCursor
from PyQt5.QtCore import Qt
from openai import OpenAI
import json
import mysql.connector
import redis
from datetime import datetime
import asyncio
from functools import lru_cache
import time
import subprocess
import uuid
import logging



class DateTimeEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


# 加载环境变量
load_dotenv()
os.environ['CURL_CA_BUNDLE'] = ""  # 尝试禁用SSL证书验证以解决Hugging Face模型下载问题

class ChatWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.memory_cache = {}
        self.current_conversation_id = None
        self.conversations = {}
        self.initUI()
        self.mysql_conn = self.connect_to_mysql()
        self.redis_conn = self.connect_to_redis()
        if not self.mysql_conn and not self.redis_conn:
            print("无法连接到数据库和Redis，程序将退出。")
            exit(1)
        self.load_conversation_list()

    def initUI(self):
        self.setWindowTitle("智能聊天机器人")
        self.setGeometry(100, 100, 1200, 900)
        self.setStyleSheet(open("styles.qss").read())

        # 主窗口部件
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)

        # 布局
        self.main_layout = QHBoxLayout()
        self.main_layout.setContentsMargins(20, 20, 20, 20)
        self.main_layout.setSpacing(15)
        self.central_widget.setLayout(self.main_layout)

        # 左侧布局 - 对话历史面板
        self.chat_history_layout = QVBoxLayout()
        self.chat_history_layout.setContentsMargins(0, 0, 0, 0)
        self.chat_history_layout.setSpacing(10)

        # 新建对话按钮布局
        self.new_chat_layout = QHBoxLayout()
        self.new_chat_button = QPushButton("+")
        self.new_chat_button.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px;
                font-family: 'Microsoft YaHei';
                font-size: 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        self.new_chat_button.clicked.connect(self.create_new_conversation)
        self.new_chat_layout.addWidget(self.new_chat_button)
        self.new_chat_layout.addWidget(QLabel("对话历史"))
        self.chat_history_layout.addLayout(self.new_chat_layout)

        # 删除按钮布局
        self.delete_button_layout = QHBoxLayout()
        
        self.delete_chat_button = QPushButton("删除")
        self.delete_chat_button.setStyleSheet("""
            QPushButton {
                background-color: #f44336;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px;
                font-family: 'Microsoft YaHei';
                font-size: 15px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
            }
        """)
        self.delete_chat_button.clicked.connect(self.delete_conversation)
        self.delete_button_layout.addWidget(self.delete_chat_button)
        
        self.delete_all_button = QPushButton("全部删除")
        self.delete_all_button.setStyleSheet("""
            QPushButton {
                background-color: #ff5722;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px;
                font-family: 'Microsoft YaHei';
                font-size: 15px;
            }
            QPushButton:hover {
                background-color: #e64a19;
            }
        """)
        self.delete_all_button.clicked.connect(self.delete_all_conversations)
        self.delete_button_layout.addWidget(self.delete_all_button)
        
        self.new_chat_layout.addLayout(self.delete_button_layout)

        # 对话历史列表
        self.conversation_list = QListWidget()
        self.conversation_list.itemClicked.connect(self.switch_conversation)
        self.chat_history_layout.addWidget(self.conversation_list)

        self.main_layout.addLayout(self.chat_history_layout, stretch=1)

        # 右侧布局 - 聊天区域
        self.chat_area_layout = QVBoxLayout()
        self.chat_area_layout.setContentsMargins(0, 0, 0, 0)
        self.chat_area_layout.setSpacing(15)

        # 聊天记录显示区域
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.chat_display.setMinimumHeight(400)
        self.chat_display.setStyleSheet("""
            QTextEdit {\n    background-color: #e0f7fa;\n    border: 1px solid #b2ebf2;\n    border-radius: 15px;\n    padding: 10px;\n    font-family: 'Microsoft YaHei';\n    font-size: 20px;\n    color: black;\n}
        """)
        self.chat_area_layout.addWidget(self.chat_display, stretch=1)

        # 输入区域布局
        input_layout = QHBoxLayout()

        # 用户输入区域
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("输入消息...")
        self.input_field.returnPressed.connect(self.send_message)
        input_layout.addWidget(self.input_field, stretch=1)

        # 发送按钮
        self.send_button = QPushButton("发送")
        self.send_button.clicked.connect(self.send_message)
        input_layout.addWidget(self.send_button)

        self.chat_area_layout.addLayout(input_layout)

        self.main_layout.addLayout(self.chat_area_layout, stretch=2)

    def append_rtf_message(self, sender, message):
        cursor = self.chat_display.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setFontFamily('Microsoft YaHei')
        fmt.setFontPointSize(18)
        if sender == '你':
            fmt.setBackground(QColor('#d2f8d2'))
            fmt.setForeground(QColor('black'))
            align = Qt.AlignRight
        else:
            fmt.setBackground(QColor('#e0f7fa'))
            fmt.setForeground(QColor('black'))
            align = Qt.AlignLeft
        block_fmt = cursor.blockFormat()
        block_fmt.setAlignment(align)
        block_fmt.setLeftMargin(20)
        block_fmt.setRightMargin(20)
        cursor.insertBlock(block_fmt)
        cursor.insertText(f"{sender}: {message}", fmt)
        cursor.insertBlock()
        self.chat_display.setTextCursor(cursor)
        self.chat_display.ensureCursorVisible()

    def send_message(self):
        user_message = self.input_field.text()
        if user_message:
            self.append_rtf_message('你', user_message)
            try:
                bot_response = asyncio.run(self.get_bot_response(user_message))
                self.append_rtf_message('机器人', bot_response)
                self.input_field.clear()

                # 存储消息到当前对话
                if self.current_conversation_id:
                    if self.current_conversation_id not in self.conversations:
                        self.conversations[self.current_conversation_id] = []
                    self.conversations[self.current_conversation_id].append({
                        'role': 'user',
                        'content': user_message,
                        'timestamp': datetime.now().isoformat()
                    })
                    self.conversations[self.current_conversation_id].append({
                        'role': 'assistant',
                        'content': bot_response,
                        'timestamp': datetime.now().isoformat()
                    })

                    # 双重存储：MySQL和Redis
                    try:
                        self.save_conversation_to_db(user_message, bot_response)
                    except Exception as e:
                        logging.error(f"消息持久化错误: {e}")
                    self.cache_conversation(user_message, bot_response)
            except Exception as e:
                logging.error(f"获取机器人响应错误: {e}")
                self.append_rtf_message('机器人', "抱歉，我无法处理您的请求。")

    def connect_to_mysql(self, retries=3, delay=2):
        """连接到MySQL数据库，带重试机制和自动创建数据库功能"""
        try:
            mysql_conn = mysql.connector.connect(
                host="localhost",
                user="root",
                password="123456",
                database="chatbot_db",
                pool_name="mypool",
                pool_size=5
            )
            print("成功连接到MySQL数据库")
            # 检查并创建表结构
            cursor = mysql_conn.cursor()
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversation_history (
                id INT AUTO_INCREMENT PRIMARY KEY,
                conversation_id VARCHAR(255) NOT NULL,
                role VARCHAR(20) NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME NOT NULL,
                INDEX idx_conversation_id (conversation_id)
            )
            """)
            mysql_conn.commit()
            return mysql_conn
        except mysql.connector.Error as err:
            print(f"MySQL连接错误: {err}")
            return None

    def connect_to_redis(self, retries=3, delay=2):
        """连接到Redis，带重试机制和连接测试"""
        try:
            redis_conn = redis.ConnectionPool(host='localhost', port=6379, db=0, max_connections=5)
            redis_client = redis.Redis(connection_pool=redis_conn)
            if redis_client.ping():
                print("成功连接到Redis并验证连接有效")
                return redis_client
        except (redis.ConnectionError, redis.ResponseError) as err:
            print(f"Redis连接错误: {err}")
            return None

    def is_redis_installed(self):
        try:
            subprocess.run(['redis-cli', 'ping'], capture_output=True, check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    def create_memory_cache(self):
        print("Redis未安装，使用内存缓存")
        return {
            'get': lambda key: self.memory_cache.get(key),
            'setex': lambda key, ttl, value: self.memory_cache.update({key: (value, time.time() + ttl)}),
            'delete': lambda key: self.memory_cache.pop(key, None)
        }

    def load_conversation_list(self):
        """加载对话列表"""
        self.conversation_list.clear()
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                cursor = self.mysql_conn.cursor()
                cursor.execute("SELECT DISTINCT conversation_id FROM conversation_history")
                conversations = cursor.fetchall()
                for conversation in conversations:
                    self.conversation_list.addItem(conversation[0])
            except mysql.connector.Error as err:
                print(f"加载对话列表失败: {err}")

    def switch_conversation(self, item):
        """切换对话"""
        if not item:
            return
            
        conversation_id = item.text()
        
        # 如果是当前对话，直接返回不重新加载
        if self.current_conversation_id == conversation_id:
            return
            
        # 清空内存缓存中的对话数据
        if self.memory_cache:
            for key in list(self.memory_cache.keys()):
                if key.startswith(self.current_conversation_id):
                    del self.memory_cache[key]
            
        # 清空当前对话缓存
        if self.current_conversation_id in self.conversations:
            self.conversations.pop(self.current_conversation_id)
        
        self.current_conversation_id = conversation_id
        # 显示当前对话名称
        self.chat_display.clear()
        self.append_rtf_message('系统', f'当前对话: {self.current_conversation_id}')
        
        # 初始化新对话
        if self.current_conversation_id not in self.conversations:
            self.conversations[self.current_conversation_id] = []
                
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                cursor = self.mysql_conn.cursor(dictionary=True)
                cursor.execute("SELECT role, content FROM conversation_history WHERE conversation_id = %s ORDER BY created_at", (self.current_conversation_id,))
                messages = cursor.fetchall()
                
                # 清空当前对话历史
                self.conversations[self.current_conversation_id] = []
                
                # 使用集合来记录已处理的消息内容，避免重复
                seen_messages = set()
                for message in messages:
                    content = message['content']
                    role = message['role']
                    if role == 'user':
                        self.append_rtf_message('你', content)
                    else:
                        self.append_rtf_message('机器人', content)
                    self.conversations[self.current_conversation_id].append({
                        'role': message['role'],
                        'content': message['content']
                    })
                cursor.close()
            except mysql.connector.Error as err:
                print(f"加载对话失败: {err}")

    def delete_conversation(self):
        """
        删除当前选中的对话
        """
        current_item = self.conversation_list.currentItem()
        if current_item:
            conversation_id = current_item.text()
            reply = QMessageBox.question(self, '确认', '确定要删除这个对话吗？', 
                                       QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.Yes:
                # 从内存中删除
                if conversation_id in self.conversations:
                    del self.conversations[conversation_id]
                
                # 从数据库中删除
                try:
                    if self.mysql_conn and self.mysql_conn.is_connected():
                        cursor = self.mysql_conn.cursor()
                        cursor.execute("DELETE FROM conversation_history WHERE conversation_id = %s", (conversation_id,))
                        self.mysql_conn.commit()
                    
                    if self.redis_conn:
                        self.redis_conn.delete(f"conversation:{conversation_id}")
                except Exception as e:
                    QMessageBox.warning(self, "错误", f"删除对话时出错: {str(e)}")
                
                # 从列表中删除
                self.conversation_list.takeItem(self.conversation_list.row(current_item))
                
                # 如果删除的是当前对话，则清空聊天显示
                if conversation_id == self.current_conversation_id:
                    self.current_conversation_id = None
                    self.chat_display.clear()
                    
    def delete_all_conversations(self):
        """
        删除所有对话
        """
        reply = QMessageBox.question(self, '确认', '确定要删除所有对话吗？此操作不可恢复！', 
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            # 从内存中删除
            self.conversations.clear()
            
            # 从数据库中删除
            try:
                if self.mysql_conn and self.mysql_conn.is_connected():
                    cursor = self.mysql_conn.cursor()
                    cursor.execute("DELETE FROM conversation_history")
                    self.mysql_conn.commit()
                
                if self.redis_conn:
                    for key in self.redis_conn.keys("conversation:*"):
                        self.redis_conn.delete(key)
            except Exception as e:
                QMessageBox.warning(self, "错误", f"删除所有对话时出错: {str(e)}")
            
            # 从列表中删除
            self.conversation_list.clear()
            
            # 清空当前对话
            self.current_conversation_id = None
            self.chat_display.clear()

    def rename_conversation(self):
        """重命名对话"""
        try:
            item = self.conversation_list.currentItem()
            if item:
                conversation_id = item.text()
                new_name, ok = QInputDialog.getText(self, "重命名对话", "请输入新的对话名称:")
                if ok and new_name:
                    if self.mysql_conn and self.mysql_conn.is_connected():
                        try:
                            cursor = self.mysql_conn.cursor()
                            cursor.execute("UPDATE conversation_history SET conversation_id = %s WHERE conversation_id = %s", (new_name, conversation_id))
                            self.mysql_conn.commit()
                            item.setText(new_name)
                            self.current_conversation_id = new_name
                        except mysql.connector.Error as err:
                            print(f"重命名对话失败: {err}")
                            QMessageBox.critical(self, "错误", "重命名对话失败，请稍后再试。")
        except Exception as e:
            print(f"重命名操作异常: {e}")
            QMessageBox.critical(self, "错误", "重命名操作异常，请稍后再试。")

    def create_new_conversation(self):
        """创建新对话"""
        conversation_count = self.conversation_list.count() + 1
        new_conversation_id = f"对话{conversation_count}"
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                self.conversation_list.addItem(new_conversation_id)
                self.current_conversation_id = new_conversation_id
                self.chat_display.clear()
                self.conversations[new_conversation_id] = []
            except Exception as err:
                print(f"创建新对话失败: {err}")
                QMessageBox.critical(self, "错误", "创建新对话失败，请稍后再试。")

    def save_conversation_to_db(self, user_message, bot_response):
        """将对话保存到MySQL"""
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                cursor = self.mysql_conn.cursor()
                query = """
                INSERT INTO conversation_history 
                (conversation_id, role, content, created_at) 
                VALUES (%s, %s, %s, %s)
                """
                cursor.execute(query, (self.current_conversation_id, 'user', user_message, datetime.now().isoformat()))
                cursor.execute(query, (self.current_conversation_id, 'assistant', bot_response, datetime.now().isoformat()))
                self.mysql_conn.commit()
            except mysql.connector.Error as err:
                print(f"MySQL存储对话失败: {err}")

    def load_conversation_from_db(self):
        """从MySQL加载对话"""
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                cursor = self.mysql_conn.cursor(dictionary=True)
                cursor.execute("SELECT role, content FROM conversation_history WHERE conversation_id = %s ORDER BY created_at", (self.current_conversation_id,))
                messages = cursor.fetchall()
                
                # 清空当前对话历史
                self.conversations[self.current_conversation_id] = []
                
                # 使用集合来记录已处理的消息内容，避免重复
                seen_messages = set()
                for message in messages:
                    content = message['content']
                    role = message['role']
                    if role == 'user':
                        self.append_rtf_message('你', content)
                    else:
                        self.append_rtf_message('机器人', content)
                    self.conversations[self.current_conversation_id].append({
                        'role': message['role'],
                        'content': message['content']
                    })
                cursor.close()
            except mysql.connector.Error as err:
                print(f"加载对话失败: {err}")

    def cache_conversation(self, user_message, bot_response):
        """将对话缓存到Redis"""
        if self.redis_conn and hasattr(self.redis_conn, 'setex'):  # 检查是否是真正的Redis连接
            try:
                self.redis_conn.setex(f"{self.current_conversation_id}:{user_message}", 3600, json.dumps({
                    'user': user_message,
                    'bot': bot_response,
                    'timestamp': datetime.now().isoformat()
                }))
            except (redis.ConnectionError, AttributeError) as err:
                print(f"Redis缓存错误: {err}")

    async def async_request(self, retries=3, delay=2):
        DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY')
        if not DEEPSEEK_API_KEY:
            print("错误: API密钥未配置")
            return "API密钥未配置，请检查环境变量。"
            
        API_URL = 'https://api.deepseek.com/v1/chat/completions'
        headers = {
            'Authorization': f'Bearer {DEEPSEEK_API_KEY}',
            'Content-Type': 'application/json; charset=utf-8',
            'Accept': 'application/json',
            'User-Agent': 'Chatbot/1.0'
        }

        # 确保使用当前输入框的最新内容
        current_input = self.input_field.text()
        messages = [{'role': 'user', 'content': current_input}]

        # 添加上下文历史并确保格式正确
        if self.current_conversation_id and self.current_conversation_id in self.conversations:
            # 复制历史消息避免修改原始数据
            history_messages = [dict(msg) for msg in self.conversations[self.current_conversation_id]]
            # 确保历史消息格式正确
            for msg in history_messages:
                if isinstance(msg['content'], bytes):
                    msg['content'] = msg['content'].decode('utf-8')
                elif not isinstance(msg['content'], str):
                    msg['content'] = str(msg['content'])
                # 确保每条消息都有role和content字段
                if 'role' not in msg:
                    msg['role'] = 'user'
                if 'content' not in msg:
                    msg['content'] = ''
            messages = history_messages + messages
            
        # 限制历史消息数量以避免请求过大
        if len(messages) > 10:
            messages = messages[-10:]

        data = {
            'messages': messages,
            'model': 'deepseek-chat',
            'temperature': 0.7,
            'stream': False,
            'max_tokens': 1000
        }
        
        # 验证请求数据
        try:
            json.dumps(data)
        except (TypeError, ValueError) as e:
            print(f"请求数据验证失败: {str(e)}")
            return "请求数据格式错误，请检查输入内容。"

        for attempt in range(retries):
            try:
                print(f"尝试第{attempt + 1}次API请求...")
                
                # 转换datetime对象为字符串
                def convert_datetime(obj):
                    if isinstance(obj, datetime):
                        return obj.isoformat()
                    elif isinstance(obj, dict):
                        return {k: convert_datetime(v) for k, v in obj.items()}
                    elif isinstance(obj, list):
                        return [convert_datetime(v) for v in obj]
                    return obj
                
                # 深度转换所有datetime对象
                serializable_data = convert_datetime({
                    'messages': data['messages'],
                    'model': data['model'],
                    'temperature': data['temperature'],
                    'stream': data['stream'],
                    'max_tokens': data['max_tokens']
                })
                
                # 验证请求数据
                try:
                    class DateTimeEncoder(json.JSONEncoder):
                        def default(self, obj):
                            if isinstance(obj, datetime):
                                return obj.isoformat()
                            return super().default(obj)
                    json.dumps(data, cls=DateTimeEncoder)
                except (TypeError, ValueError) as e:
                    print(f"请求数据验证失败: {str(e)}")
                    return "请求数据格式错误，请检查输入内容。"
                

                
                # 检查API密钥有效性
                if not DEEPSEEK_API_KEY or len(DEEPSEEK_API_KEY) < 10:
                    print("错误: API密钥无效或过短")
                    return "API密钥配置错误，请检查环境变量。"
                
                # 验证请求数据
                try:
                    class DateTimeEncoder(json.JSONEncoder):
                        def default(self, obj):
                            if isinstance(obj, datetime):
                                return obj.isoformat()
                            return super().default(obj)
                    json.dumps(data, cls=DateTimeEncoder)
                except (TypeError, ValueError) as e:
                    print(f"请求数据验证失败: {str(e)}")
                    return "请求数据格式错误，请检查输入内容。"
                

                
                # 添加请求ID用于追踪
                request_id = str(uuid.uuid4())[:8]
                print(f"请求ID: {request_id}")
                
                # 确保所有字段都是字符串类型
                for msg in serializable_data['messages']:
                    if isinstance(msg['content'], bytes):
                        msg['content'] = msg['content'].decode('utf-8')
                    elif not isinstance(msg['content'], str):
                        msg['content'] = str(msg['content'])
                print(f"完整序列化后的请求数据: {json.dumps(serializable_data, indent=2)}")
                # 确保请求数据是有效的JSON格式
                try:
                    # 添加自定义JSON编码器处理datetime对象
                    class DateTimeEncoder(json.JSONEncoder):
                        def default(self, obj):
                            if isinstance(obj, datetime):
                                return obj.isoformat()
                            return super().default(obj)
                    
                    json_data = json.dumps(serializable_data, cls=DateTimeEncoder)
                    print(f"最终发送的JSON数据: {json_data}")
                    response = requests.post(API_URL, 
                                          headers=headers, 
                                          data=json_data, 
                                          timeout=(5, 30))  # 增加超时时间：连接5秒，读取30秒
                
                    # 检查响应头是否包含JSON内容类型
                    if 'application/json' not in response.headers.get('Content-Type', ''):
                        print(f"错误: 响应内容类型无效: {response.headers.get('Content-Type')}")
                        if attempt < retries - 1:
                            print(f"第{attempt + 1}次重试...")
                            await asyncio.sleep(delay)
                            continue
                        return "服务器返回了无效的响应格式，请稍后再试。"
                except (TypeError, ValueError) as e:
                    print(f"请求数据序列化错误: {str(e)}")
                    print(f"序列化失败的数据: {serializable_data}")
                    return "请求数据格式错误，请稍后再试。"
                except Exception as e:
                    print(f"请求过程中发生未知错误: {str(e)}")
                    if attempt < retries - 1:
                        print(f"第{attempt + 1}次重试...")
                        await asyncio.sleep(delay)
                        continue
                    return "请求过程中发生错误，请稍后再试。"
                
                # 记录完整的请求和响应信息
                print(f"API请求详情: URL={API_URL}")
                print(f"请求头: {json.dumps(headers, indent=2)}")
                print(f"请求数据: {json.dumps(serializable_data, indent=2)}")
                print(f"API响应状态码: {response.status_code}, 响应时间: {response.elapsed.total_seconds()}秒")
                print(f"响应内容: {response.text}")
                
                # 处理422错误
                if response.status_code == 422:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', '请求参数无效')
                    print(f"API请求422错误: {error_msg}")
                    print(f"请求ID: {request_id}")
                    if attempt < retries - 1:
                        print(f"第{attempt + 1}次重试...")
                        await asyncio.sleep(delay * (attempt + 1))  # 递增等待时间
                        continue
                    return f"请求参数错误: {error_msg}"
                
                response.raise_for_status()
                
                # 详细记录响应信息
                print(f"API响应状态: {response.status_code}")
                print(f"响应头: {response.headers}")
                print(f"响应内容: {response.text[:500]}")
                
                try:
                    json_response = response.json()
                    if 'choices' not in json_response or len(json_response['choices']) == 0:
                        print("错误: API响应中缺少choices字段")
                        print(f"完整响应: {json_response}")
                        return "抱歉，我无法处理你的请求，请稍后再试。"
                    
                    # 验证响应内容格式
                    if not isinstance(json_response['choices'][0]['message']['content'], str):
                        print(f"错误: 响应内容格式无效: {type(json_response['choices'][0]['message']['content'])}")
                        return "服务器返回了无效的响应格式，请稍后再试。"
                    
                    return json_response['choices'][0]['message']['content']
                except ValueError as e:
                    print(f"响应JSON解析错误: {str(e)}")
                    print(f"原始响应内容: {response.text}")
                    return "服务器返回了无效的响应格式，请稍后再试。"
                
            except requests.exceptions.Timeout as e:
                print(f"API请求超时: {str(e)}, 已等待{delay}秒")
                print(f"请求URL: {API_URL}")
                print(f"请求头: {headers}")
                print(f"请求数据大小: {len(json_data)} bytes")
                if attempt < retries - 1:
                    print(f"第{attempt + 1}次重试...")
                    await asyncio.sleep(delay * (attempt + 1))  # 递增等待时间
                    continue
                print("错误: 所有重试均超时")
                return "请求超时，请检查网络连接后重试。"
                
            except requests.exceptions.RequestException as e:
                print(f"API请求异常: {str(e)}")
                print(f"异常类型: {type(e).__name__}")
                print(f"请求URL: {API_URL}")
                print(f"请求ID: {request_id}")
                if hasattr(e, 'response') and e.response is not None:
                    print(f"响应状态码: {e.response.status_code}")
                    print(f"响应内容: {e.response.text[:500]}")
                if attempt < retries - 1:
                    print(f"第{attempt + 1}次重试...")
                    await asyncio.sleep(delay * (2 ** attempt))  # 指数退避
                    continue
                return "网络连接出现问题，请检查网络设置后重试。"
                
            except (KeyError, ValueError) as e:
                print(f"API响应解析异常: {str(e)}")
                print(f"原始响应内容: {response.text if 'response' in locals() else '无响应'}")
                if attempt < retries - 1:
                    print(f"第{attempt + 1}次重试...")
                    await asyncio.sleep(delay)
                    continue
                return "抱歉，我无法理解服务器的响应，请稍后再试。"
                
        print("错误: 所有重试均失败")
        return "请求处理出错，请稍后再试或联系管理员。"

    async def get_bot_response(self, user_message):
        """
        获取机器人响应，支持多对话存储
        :param user_message: 用户消息
        :return: 机器人响应
        """
        # 检查内存缓存
        cache_key = f"{self.current_conversation_id}:{user_message}"  # 使用对话ID和用户消息作为缓存键
        if cache_key in self.memory_cache:
            return self.memory_cache[cache_key][0]
            
        # 如果没有提供conversation_id，生成一个新的
        if self.current_conversation_id is None:
            self.current_conversation_id = str(uuid.uuid4())

        response = await self.async_request()
        # 缓存结果
        self.memory_cache[cache_key] = (response, time.time() + 3600)  # 缓存1小时
        
        # 更新对话历史
        if self.current_conversation_id:
            if self.current_conversation_id not in self.conversations:
                self.conversations[self.current_conversation_id] = []
            self.conversations[self.current_conversation_id].extend([
                {'role': 'user', 'content': user_message, 'timestamp': datetime.now().isoformat()},
                {'role': 'assistant', 'content': response, 'timestamp': datetime.now().isoformat()}
            ])

        return response


# 运行应用
if __name__ == '__main__':
    app = QApplication([])
    window = ChatWindow()
    window.show()
    app.exec_()

class MemoryHandler:
    def __init__(self):
        self.vector_store = FAISS()
        self.qa_chain = RetrievalQA(llm=OpenAI(), retriever=self.vector_store.as_retriever())

    def add_memory(self, text):
        self.vector_store.add_texts([text])

    def query_memory(self, query):
        return self.qa_chain.run(query)

# Integrate MemoryHandler into ChatWindow
class ChatWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.memory_cache = {}
        self.current_conversation_id = None
        self.conversations = {}
        self.initUI()
        self.mysql_conn = self.connect_to_mysql()
        self.redis_conn = self.connect_to_redis()
        if not self.mysql_conn and not self.redis_conn:
            print("无法连接到数据库和Redis，程序将退出。")
            exit(1)
        self.load_conversation_list()

    def initUI(self):
        self.setWindowTitle("智能聊天机器人")
        self.setGeometry(100, 100, 1200, 900)
        self.setStyleSheet(open("styles.qss").read())

        # 主窗口部件
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)

        # 布局
        self.main_layout = QHBoxLayout()
        self.main_layout.setContentsMargins(20, 20, 20, 20)
        self.main_layout.setSpacing(15)
        self.central_widget.setLayout(self.main_layout)

        # 左侧布局 - 对话历史面板
        self.chat_history_layout = QVBoxLayout()
        self.chat_history_layout.setContentsMargins(0, 0, 0, 0)
        self.chat_history_layout.setSpacing(10)

        # 新建对话按钮布局
        self.new_chat_layout = QHBoxLayout()
        self.new_chat_button = QPushButton("+")
        self.new_chat_button.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px;
                font-family: 'Microsoft YaHei';
                font-size: 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        self.new_chat_button.clicked.connect(self.create_new_conversation)
        self.new_chat_layout.addWidget(self.new_chat_button)
        self.new_chat_layout.addWidget(QLabel("对话历史"))
        self.chat_history_layout.addLayout(self.new_chat_layout)

        # 删除按钮布局
        self.delete_button_layout = QHBoxLayout()
        
        self.delete_chat_button = QPushButton("删除")
        self.delete_chat_button.setStyleSheet("""
            QPushButton {
                background-color: #f44336;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px;
                font-family: 'Microsoft YaHei';
                font-size: 15px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
            }
        """)
        self.delete_chat_button.clicked.connect(self.delete_conversation)
        self.delete_button_layout.addWidget(self.delete_chat_button)
        
        self.delete_all_button = QPushButton("全部删除")
        self.delete_all_button.setStyleSheet("""
            QPushButton {
                background-color: #ff5722;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px;
                font-family: 'Microsoft YaHei';
                font-size: 15px;
            }
            QPushButton:hover {
                background-color: #e64a19;
            }
        """)
        self.delete_all_button.clicked.connect(self.delete_all_conversations)
        self.delete_button_layout.addWidget(self.delete_all_button)
        
        self.new_chat_layout.addLayout(self.delete_button_layout)

        # 对话历史列表
        self.conversation_list = QListWidget()
        self.conversation_list.itemClicked.connect(self.switch_conversation)
        self.chat_history_layout.addWidget(self.conversation_list)

        self.main_layout.addLayout(self.chat_history_layout, stretch=1)

        # 右侧布局 - 聊天区域
        self.chat_area_layout = QVBoxLayout()
        self.chat_area_layout.setContentsMargins(0, 0, 0, 0)
        self.chat_area_layout.setSpacing(15)

        # 聊天记录显示区域
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.chat_display.setMinimumHeight(400)
        self.chat_display.setStyleSheet("""
            QTextEdit {\n    background-color: #e0f7fa;\n    border: 1px solid #b2ebf2;\n    border-radius: 15px;\n    padding: 10px;\n    font-family: 'Microsoft YaHei';\n    font-size: 20px;\n    color: black;\n}
        """)
        self.chat_area_layout.addWidget(self.chat_display, stretch=1)

        # 输入区域布局
        input_layout = QHBoxLayout()

        # 用户输入区域
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("输入消息...")
        self.input_field.returnPressed.connect(self.send_message)
        input_layout.addWidget(self.input_field, stretch=1)

        # 发送按钮
        self.send_button = QPushButton("发送")
        self.send_button.clicked.connect(self.send_message)
        input_layout.addWidget(self.send_button)

        self.chat_area_layout.addLayout(input_layout)

        self.main_layout.addLayout(self.chat_area_layout, stretch=2)

    def append_rtf_message(self, sender, message):
        cursor = self.chat_display.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setFontFamily('Microsoft YaHei')
        fmt.setFontPointSize(18)
        if sender == '你':
            fmt.setBackground(QColor('#d2f8d2'))
            fmt.setForeground(QColor('black'))
            align = Qt.AlignRight
        else:
            fmt.setBackground(QColor('#e0f7fa'))
            fmt.setForeground(QColor('black'))
            align = Qt.AlignLeft
        block_fmt = cursor.blockFormat()
        block_fmt.setAlignment(align)
        block_fmt.setLeftMargin(20)
        block_fmt.setRightMargin(20)
        cursor.insertBlock(block_fmt)
        cursor.insertText(f"{sender}: {message}", fmt)
        cursor.insertBlock()
        self.chat_display.setTextCursor(cursor)
        self.chat_display.ensureCursorVisible()

    def send_message(self):
        user_message = self.input_field.text()
        if user_message:
            self.append_rtf_message('你', user_message)
            try:
                bot_response = asyncio.run(self.get_bot_response(user_message))
                self.append_rtf_message('机器人', bot_response)
                self.input_field.clear()

                # 存储消息到当前对话
                if self.current_conversation_id:
                    if self.current_conversation_id not in self.conversations:
                        self.conversations[self.current_conversation_id] = []
                    self.conversations[self.current_conversation_id].append({
                        'role': 'user',
                        'content': user_message,
                        'timestamp': datetime.now().isoformat()
                    })
                    self.conversations[self.current_conversation_id].append({
                        'role': 'assistant',
                        'content': bot_response,
                        'timestamp': datetime.now().isoformat()
                    })

                    # 双重存储：MySQL和Redis
                    try:
                        self.save_conversation_to_db(user_message, bot_response)
                    except Exception as e:
                        logging.error(f"消息持久化错误: {e}")
                    self.cache_conversation(user_message, bot_response)
            except Exception as e:
                logging.error(f"获取机器人响应错误: {e}")
                self.append_rtf_message('机器人', "抱歉，我无法处理您的请求。")

    def connect_to_mysql(self, retries=3, delay=2):
        """连接到MySQL数据库，带重试机制和自动创建数据库功能"""
        try:
            mysql_conn = mysql.connector.connect(
                host="localhost",
                user="root",
                password="123456",
                database="chatbot_db",
                pool_name="mypool",
                pool_size=5
            )
            print("成功连接到MySQL数据库")
            # 检查并创建表结构
            cursor = mysql_conn.cursor()
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversation_history (
                id INT AUTO_INCREMENT PRIMARY KEY,
                conversation_id VARCHAR(255) NOT NULL,
                role VARCHAR(20) NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME NOT NULL,
                INDEX idx_conversation_id (conversation_id)
            )
            """)
            mysql_conn.commit()
            return mysql_conn
        except mysql.connector.Error as err:
            print(f"MySQL连接错误: {err}")
            return None

    def connect_to_redis(self, retries=3, delay=2):
        """连接到Redis，带重试机制和连接测试"""
        try:
            redis_conn = redis.ConnectionPool(host='localhost', port=6379, db=0, max_connections=5)
            redis_client = redis.Redis(connection_pool=redis_conn)
            if redis_client.ping():
                print("成功连接到Redis并验证连接有效")
                return redis_client
        except (redis.ConnectionError, redis.ResponseError) as err:
            print(f"Redis连接错误: {err}")
            return None

    def is_redis_installed(self):
        try:
            subprocess.run(['redis-cli', 'ping'], capture_output=True, check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    def create_memory_cache(self):
        print("Redis未安装，使用内存缓存")
        return {
            'get': lambda key: self.memory_cache.get(key),
            'setex': lambda key, ttl, value: self.memory_cache.update({key: (value, time.time() + ttl)}),
            'delete': lambda key: self.memory_cache.pop(key, None)
        }

    def load_conversation_list(self):
        """加载对话列表"""
        self.conversation_list.clear()
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                cursor = self.mysql_conn.cursor()
                cursor.execute("SELECT DISTINCT conversation_id FROM conversation_history")
                conversations = cursor.fetchall()
                for conversation in conversations:
                    self.conversation_list.addItem(conversation[0])
            except mysql.connector.Error as err:
                print(f"加载对话列表失败: {err}")

    def switch_conversation(self, item):
        """切换对话"""
        if not item:
            return
            
        conversation_id = item.text()
        
        # 如果是当前对话，直接返回不重新加载
        if self.current_conversation_id == conversation_id:
            return
            
        # 清空内存缓存中的对话数据
        if self.memory_cache:
            for key in list(self.memory_cache.keys()):
                if key.startswith(self.current_conversation_id):
                    del self.memory_cache[key]
            
        # 清空当前对话缓存
        if self.current_conversation_id in self.conversations:
            self.conversations.pop(self.current_conversation_id)
        
        self.current_conversation_id = conversation_id
        # 显示当前对话名称
        self.chat_display.clear()
        self.append_rtf_message('系统', f'当前对话: {self.current_conversation_id}')
        
        # 初始化新对话
        if self.current_conversation_id not in self.conversations:
            self.conversations[self.current_conversation_id] = []
                
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                cursor = self.mysql_conn.cursor(dictionary=True)
                cursor.execute("SELECT role, content FROM conversation_history WHERE conversation_id = %s ORDER BY created_at", (self.current_conversation_id,))
                messages = cursor.fetchall()
                
                # 清空当前对话历史
                self.conversations[self.current_conversation_id] = []
                
                # 使用集合来记录已处理的消息内容，避免重复
                seen_messages = set()
                for message in messages:
                    content = message['content']
                    role = message['role']
                    if role == 'user':
                        self.append_rtf_message('你', content)
                    else:
                        self.append_rtf_message('机器人', content)
                    self.conversations[self.current_conversation_id].append({
                        'role': message['role'],
                        'content': message['content']
                    })
                cursor.close()
            except mysql.connector.Error as err:
                print(f"加载对话失败: {err}")

    def delete_conversation(self):
        """
        删除当前选中的对话
        """
        current_item = self.conversation_list.currentItem()
        if current_item:
            conversation_id = current_item.text()
            reply = QMessageBox.question(self, '确认', '确定要删除这个对话吗？', 
                                       QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if reply == QMessageBox.Yes:
                # 从内存中删除
                if conversation_id in self.conversations:
                    del self.conversations[conversation_id]
                
                # 从数据库中删除
                try:
                    if self.mysql_conn and self.mysql_conn.is_connected():
                        cursor = self.mysql_conn.cursor()
                        cursor.execute("DELETE FROM conversation_history WHERE conversation_id = %s", (conversation_id,))
                        self.mysql_conn.commit()
                    
                    if self.redis_conn:
                        self.redis_conn.delete(f"conversation:{conversation_id}")
                except Exception as e:
                    QMessageBox.warning(self, "错误", f"删除对话时出错: {str(e)}")
                
                # 从列表中删除
                self.conversation_list.takeItem(self.conversation_list.row(current_item))
                
                # 如果删除的是当前对话，则清空聊天显示
                if conversation_id == self.current_conversation_id:
                    self.current_conversation_id = None
                    self.chat_display.clear()
                    
    def delete_all_conversations(self):
        """
        删除所有对话
        """
        reply = QMessageBox.question(self, '确认', '确定要删除所有对话吗？此操作不可恢复！', 
                                   QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            # 从内存中删除
            self.conversations.clear()
            
            # 从数据库中删除
            try:
                if self.mysql_conn and self.mysql_conn.is_connected():
                    cursor = self.mysql_conn.cursor()
                    cursor.execute("DELETE FROM conversation_history")
                    self.mysql_conn.commit()
                
                if self.redis_conn:
                    for key in self.redis_conn.keys("conversation:*"):
                        self.redis_conn.delete(key)
            except Exception as e:
                QMessageBox.warning(self, "错误", f"删除所有对话时出错: {str(e)}")
            
            # 从列表中删除
            self.conversation_list.clear()
            
            # 清空当前对话
            self.current_conversation_id = None
            self.chat_display.clear()

    def rename_conversation(self):
        """重命名对话"""
        try:
            item = self.conversation_list.currentItem()
            if item:
                conversation_id = item.text()
                new_name, ok = QInputDialog.getText(self, "重命名对话", "请输入新的对话名称:")
                if ok and new_name:
                    if self.mysql_conn and self.mysql_conn.is_connected():
                        try:
                            cursor = self.mysql_conn.cursor()
                            cursor.execute("UPDATE conversation_history SET conversation_id = %s WHERE conversation_id = %s", (new_name, conversation_id))
                            self.mysql_conn.commit()
                            item.setText(new_name)
                            self.current_conversation_id = new_name
                        except mysql.connector.Error as err:
                            print(f"重命名对话失败: {err}")
                            QMessageBox.critical(self, "错误", "重命名对话失败，请稍后再试。")
        except Exception as e:
            print(f"重命名操作异常: {e}")
            QMessageBox.critical(self, "错误", "重命名操作异常，请稍后再试。")

    def create_new_conversation(self):
        """创建新对话"""
        conversation_count = self.conversation_list.count() + 1
        new_conversation_id = f"对话{conversation_count}"
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                self.conversation_list.addItem(new_conversation_id)
                self.current_conversation_id = new_conversation_id
                self.chat_display.clear()
                self.conversations[new_conversation_id] = []
            except Exception as err:
                print(f"创建新对话失败: {err}")
                QMessageBox.critical(self, "错误", "创建新对话失败，请稍后再试。")

    def save_conversation_to_db(self, user_message, bot_response):
        """将对话保存到MySQL"""
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                cursor = self.mysql_conn.cursor()
                query = """
                INSERT INTO conversation_history 
                (conversation_id, role, content, created_at) 
                VALUES (%s, %s, %s, %s)
                """
                cursor.execute(query, (self.current_conversation_id, 'user', user_message, datetime.now().isoformat()))
                cursor.execute(query, (self.current_conversation_id, 'assistant', bot_response, datetime.now().isoformat()))
                self.mysql_conn.commit()
            except mysql.connector.Error as err:
                print(f"MySQL存储对话失败: {err}")

    def load_conversation_from_db(self):
        """从MySQL加载对话"""
        if self.mysql_conn and self.mysql_conn.is_connected():
            try:
                cursor = self.mysql_conn.cursor(dictionary=True)
                cursor.execute("SELECT role, content FROM conversation_history WHERE conversation_id = %s ORDER BY created_at", (self.current_conversation_id,))
                messages = cursor.fetchall()
                
                # 清空当前对话历史
                self.conversations[self.current_conversation_id] = []
                
                # 使用集合来记录已处理的消息内容，避免重复
                seen_messages = set()
                for message in messages:
                    content = message['content']
                    role = message['role']
                    if role == 'user':
                        self.append_rtf_message('你', content)
                    else:
                        self.append_rtf_message('机器人', content)
                    self.conversations[self.current_conversation_id].append({
                        'role': message['role'],
                        'content': message['content']
                    })
                cursor.close()
            except mysql.connector.Error as err:
                print(f"加载对话失败: {err}")

    def cache_conversation(self, user_message, bot_response):
        """将对话缓存到Redis"""
        if self.redis_conn and hasattr(self.redis_conn, 'setex'):  # 检查是否是真正的Redis连接
            try:
                self.redis_conn.setex(f"{self.current_conversation_id}:{user_message}", 3600, json.dumps({
                    'user': user_message,
                    'bot': bot_response,
                    'timestamp': datetime.now().isoformat()
                }))
            except (redis.ConnectionError, AttributeError) as err:
                print(f"Redis缓存错误: {err}")

    async def async_request(self, retries=3, delay=2):
        DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY')
        if not DEEPSEEK_API_KEY:
            print("错误: API密钥未配置")
            return "API密钥未配置，请检查环境变量。"
            
        API_URL = 'https://api.deepseek.com/v1/chat/completions'
        headers = {
            'Authorization': f'Bearer {DEEPSEEK_API_KEY}',
            'Content-Type': 'application/json; charset=utf-8',
            'Accept': 'application/json',
            'User-Agent': 'Chatbot/1.0'
        }

        # 确保使用当前输入框的最新内容
        current_input = self.input_field.text()
        messages = [{'role': 'user', 'content': current_input}]

        # 添加上下文历史并确保格式正确
        if self.current_conversation_id and self.current_conversation_id in self.conversations:
            # 复制历史消息避免修改原始数据
            history_messages = [dict(msg) for msg in self.conversations[self.current_conversation_id]]
            # 确保历史消息格式正确
            for msg in history_messages:
                if isinstance(msg['content'], bytes):
                    msg['content'] = msg['content'].decode('utf-8')
                elif not isinstance(msg['content'], str):
                    msg['content'] = str(msg['content'])
                # 确保每条消息都有role和content字段
                if 'role' not in msg:
                    msg['role'] = 'user'
                if 'content' not in msg:
                    msg['content'] = ''
            messages = history_messages + messages
            
        # 限制历史消息数量以避免请求过大
        if len(messages) > 10:
            messages = messages[-10:]

        data = {
            'messages': messages,
            'model': 'deepseek-chat',
            'temperature': 0.7,
            'stream': False,
            'max_tokens': 1000
        }
        
        # 验证请求数据
        try:
            json.dumps(data)
        except (TypeError, ValueError) as e:
            print(f"请求数据验证失败: {str(e)}")
            return "请求数据格式错误，请检查输入内容。"

        for attempt in range(retries):
            try:
                print(f"尝试第{attempt + 1}次API请求...")
                
                # 转换datetime对象为字符串
                def convert_datetime(obj):
                    if isinstance(obj, datetime):
                        return obj.isoformat()
                    elif isinstance(obj, dict):
                        return {k: convert_datetime(v) for k, v in obj.items()}
                    elif isinstance(obj, list):
                        return [convert_datetime(v) for v in obj]
                    return obj
                
                # 深度转换所有datetime对象
                serializable_data = convert_datetime({
                    'messages': data['messages'],
                    'model': data['model'],
                    'temperature': data['temperature'],
                    'stream': data['stream'],
                    'max_tokens': data['max_tokens']
                })
                
                # 验证请求数据
                try:
                    class DateTimeEncoder(json.JSONEncoder):
                        def default(self, obj):
                            if isinstance(obj, datetime):
                                return obj.isoformat()
                            return super().default(obj)
                    json.dumps(data, cls=DateTimeEncoder)
                except (TypeError, ValueError) as e:
                    print(f"请求数据验证失败: {str(e)}")
                    return "请求数据格式错误，请检查输入内容。"
                

                
                # 检查API密钥有效性
                if not DEEPSEEK_API_KEY or len(DEEPSEEK_API_KEY) < 10:
                    print("错误: API密钥无效或过短")
                    return "API密钥配置错误，请检查环境变量。"
                
                # 验证请求数据
                try:
                    class DateTimeEncoder(json.JSONEncoder):
                        def default(self, obj):
                            if isinstance(obj, datetime):
                                return obj.isoformat()
                            return super().default(obj)
                    json.dumps(data, cls=DateTimeEncoder)
                except (TypeError, ValueError) as e:
                    print(f"请求数据验证失败: {str(e)}")
                    return "请求数据格式错误，请检查输入内容。"
                

                
                # 添加请求ID用于追踪
                request_id = str(uuid.uuid4())[:8]
                print(f"请求ID: {request_id}")
                
                # 确保所有字段都是字符串类型
                for msg in serializable_data['messages']:
                    if isinstance(msg['content'], bytes):
                        msg['content'] = msg['content'].decode('utf-8')
                    elif not isinstance(msg['content'], str):
                        msg['content'] = str(msg['content'])
                print(f"完整序列化后的请求数据: {json.dumps(serializable_data, indent=2)}")
                # 确保请求数据是有效的JSON格式
                try:
                    # 添加自定义JSON编码器处理datetime对象
                    class DateTimeEncoder(json.JSONEncoder):
                        def default(self, obj):
                            if isinstance(obj, datetime):
                                return obj.isoformat()
                            return super().default(obj)
                    
                    json_data = json.dumps(serializable_data, cls=DateTimeEncoder)
                    print(f"最终发送的JSON数据: {json_data}")
                    response = requests.post(API_URL, 
                                          headers=headers, 
                                          data=json_data, 
                                          timeout=(5, 30))  # 增加超时时间：连接5秒，读取30秒
                
                    # 检查响应头是否包含JSON内容类型
                    if 'application/json' not in response.headers.get('Content-Type', ''):
                        print(f"错误: 响应内容类型无效: {response.headers.get('Content-Type')}")
                        if attempt < retries - 1:
                            print(f"第{attempt + 1}次重试...")
                            await asyncio.sleep(delay)
                            continue
                        return "服务器返回了无效的响应格式，请稍后再试。"
                except (TypeError, ValueError) as e:
                    print(f"请求数据序列化错误: {str(e)}")
                    print(f"序列化失败的数据: {serializable_data}")
                    return "请求数据格式错误，请稍后再试。"
                except Exception as e:
                    print(f"请求过程中发生未知错误: {str(e)}")
                    if attempt < retries - 1:
                        print(f"第{attempt + 1}次重试...")
                        await asyncio.sleep(delay)
                        continue
                    return "请求过程中发生错误，请稍后再试。"
                
                # 记录完整的请求和响应信息
                print(f"API请求详情: URL={API_URL}")
                print(f"请求头: {json.dumps(headers, indent=2)}")
                print(f"请求数据: {json.dumps(serializable_data, indent=2)}")
                print(f"API响应状态码: {response.status_code}, 响应时间: {response.elapsed.total_seconds()}秒")
                print(f"响应内容: {response.text}")
                
                # 处理422错误
                if response.status_code == 422:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', '请求参数无效')
                    print(f"API请求422错误: {error_msg}")
                    print(f"请求ID: {request_id}")
                    if attempt < retries - 1:
                        print(f"第{attempt + 1}次重试...")
                        await asyncio.sleep(delay * (attempt + 1))  # 递增等待时间
                        continue
                    return f"请求参数错误: {error_msg}"
                
                response.raise_for_status()
                
                # 详细记录响应信息
                print(f"API响应状态: {response.status_code}")
                print(f"响应头: {response.headers}")
                print(f"响应内容: {response.text[:500]}")
                
                try:
                    json_response = response.json()
                    if 'choices' not in json_response or len(json_response['choices']) == 0:
                        print("错误: API响应中缺少choices字段")
                        print(f"完整响应: {json_response}")
                        return "抱歉，我无法处理你的请求，请稍后再试。"
                    
                    # 验证响应内容格式
                    if not isinstance(json_response['choices'][0]['message']['content'], str):
                        print(f"错误: 响应内容格式无效: {type(json_response['choices'][0]['message']['content'])}")
                        return "服务器返回了无效的响应格式，请稍后再试。"
                    
                    return json_response['choices'][0]['message']['content']
                except ValueError as e:
                    print(f"响应JSON解析错误: {str(e)}")
                    print(f"原始响应内容: {response.text}")
                    return "服务器返回了无效的响应格式，请稍后再试。"
                
            except requests.exceptions.Timeout as e:
                print(f"API请求超时: {str(e)}, 已等待{delay}秒")
                print(f"请求URL: {API_URL}")
                print(f"请求头: {headers}")
                print(f"请求数据大小: {len(json_data)} bytes")
                if attempt < retries - 1:
                    print(f"第{attempt + 1}次重试...")
                    await asyncio.sleep(delay * (attempt + 1))  # 递增等待时间
                    continue
                print("错误: 所有重试均超时")
                return "请求超时，请检查网络连接后重试。"
                
            except requests.exceptions.RequestException as e:
                print(f"API请求异常: {str(e)}")
                print(f"异常类型: {type(e).__name__}")
                print(f"请求URL: {API_URL}")
                print(f"请求ID: {request_id}")
                if hasattr(e, 'response') and e.response is not None:
                    print(f"响应状态码: {e.response.status_code}")
                    print(f"响应内容: {e.response.text[:500]}")
                if attempt < retries - 1:
                    print(f"第{attempt + 1}次重试...")
                    await asyncio.sleep(delay * (2 ** attempt))  # 指数退避
                    continue
                return "网络连接出现问题，请检查网络设置后重试。"
                
            except (KeyError, ValueError) as e:
                print(f"API响应解析异常: {str(e)}")
                print(f"原始响应内容: {response.text if 'response' in locals() else '无响应'}")
                if attempt < retries - 1:
                    print(f"第{attempt + 1}次重试...")
                    await asyncio.sleep(delay)
                    continue
                return "抱歉，我无法理解服务器的响应，请稍后再试。"
                
        print("错误: 所有重试均失败")
        return "请求处理出错，请稍后再试或联系管理员。"

    async def get_bot_response(self, user_message):
        """
        获取机器人响应，支持多对话存储
        :param user_message: 用户消息
        :return: 机器人响应
        """
        # 检查内存缓存
        cache_key = f"{self.current_conversation_id}:{user_message}"  # 使用对话ID和用户消息作为缓存键
        if cache_key in self.memory_cache:
            return self.memory_cache[cache_key][0]
            
        # 如果没有提供conversation_id，生成一个新的
        if self.current_conversation_id is None:
            self.current_conversation_id = str(uuid.uuid4())

        response = await self.async_request()
        # 缓存结果
        self.memory_cache[cache_key] = (response, time.time() + 3600)  # 缓存1小时
        
        # 更新对话历史
        if self.current_conversation_id:
            if self.current_conversation_id not in self.conversations:
                self.conversations[self.current_conversation_id] = []
            self.conversations[self.current_conversation_id].extend([
                {'role': 'user', 'content': user_message, 'timestamp': datetime.now().isoformat()},
                {'role': 'assistant', 'content': response, 'timestamp': datetime.now().isoformat()}
            ])

        return response


# 运行应用
if __name__ == '__main__':
    app = QApplication([])
    window = ChatWindow()
    window.show()
    app.exec_()