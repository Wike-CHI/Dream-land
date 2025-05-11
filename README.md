# 智能聊天机器人

这是一个基于 Python、PyQt5、OpenAI API、MySQL 和 Redis 构建的智能聊天机器人项目。

## 功能

- 与 AI 进行多轮对话
- 保存和加载对话历史
- 支持多个独立对话
- 使用 Redis 缓存对话数据以提高性能
- 使用 MySQL 存储长期对话记录

## 技术栈

- **前端**: PyQt5
- **AI 模型**: OpenAI API (DeepSeek)当然你要使用什么api都可以
- **数据库**: MySQL
- **缓存**: Redis
- **语言**: Python

## 安装与运行

1. **克隆仓库**

   ```bash
   git clone <repository_url>
   cd python智能聊天机器人
   ```
2. **创建并激活虚拟环境** (推荐)

   ```bash
   python -m venv venv
   # Windows
   .\venv\Scripts\activate
   # macOS/Linux
   source venv/bin/activate
   ```
3. **安装依赖**

   ```bash
   pip install -r requirements.txt
   ```

   *注意: 你可能需要手动创建 `requirements.txt` 文件，包含项目所需的所有库，例如：*

   ```txt
   PyQt5
   openai
   mysql-connector-python
   redis
   python-dotenv
   requests
   ```
4. **配置环境变量**

   在项目根目录下创建一个 `.env` 文件，并填入以下内容：

   ```env
   DEEPSEEK_API_KEY="your_deepseek_api_key"

   MYSQL_HOST="localhost"
   MYSQL_USER="your_mysql_user"
   MYSQL_PASSWORD="your_mysql_password"
   MYSQL_DB="chatbot_db"

   REDIS_HOST="localhost"
   REDIS_PORT="6379"
   REDIS_DB="0"
   ```

   请将 `your_deepseek_api_key`、`your_mysql_user` 和 `your_mysql_password` 替换为你的实际凭据。
   如果你的 MySQL 或 Redis 服务不在本地或使用了不同的端口/数据库，请相应修改 `MYSQL_HOST`, `MYSQL_DB`, `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB`。
5. **确保 MySQL 和 Redis 服务正在运行**

   你需要一个正在运行的 MySQL 服务器和 Redis 服务器。如果 `chatbot_db` 数据库不存在，程序在首次连接时会尝试创建它以及所需的表。
6. **运行应用**

   ```bash
   python chatbot.py
   ```

## 项目结构

```
python智能聊天机器人/
├── .env                # 环境变量 (不应提交到 Git)
├── .gitignore          # 指定 Git 忽略的文件
├── chatbot.py          # 主要应用逻辑和 UI
├── styles.qss          # PyQt5 样式表
└── README.md           # 项目说明文档
```

## 注意事项

- 确保你的 DeepSeek API 密钥有足够的配额。
- 数据库连接信息和 API 密钥通过 `.env` 文件加载，请勿将其直接硬编码到代码中或提交到版本控制系统。
- `.gitignore` 文件已配置为忽略 `.env` 文件。

## 如何贡献

欢迎提供意见和修改，非常感谢你们的支持。
