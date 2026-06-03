# 智能高考组卷网

AI 驱动的智能高考模拟考试系统 -- 自动搜集高考试卷，AI 智能组卷，精准提升学习能力。

## 功能特点

- **AI 智能组卷** -- 知识点均衡覆盖、难度科学配比、题型多样化搭配
- **4 种组卷模式** -- 随机 / 知识点均衡 / 自适应难度 / 薄弱点强化
- **自适应学习路径** -- 分析知识点掌握度、前置知识链追踪、个性化学习计划
- **挑战模式** -- 生成挑战码多人同卷竞赛，实时排行榜
- **学习分析** -- 成绩趋势、知识点掌握度统计、错题详细解析
- **智能答案匹配** -- 支持数值等价、分数/百分比、单位换算、数学符号归一化
- **响应式设计** -- Tailwind CSS 暗色主题，适配手机/平板/电脑
- **用户系统** -- 注册登录，学习记录持久化
- **Docker 部署** -- 一键容器化部署

## 快速开始

### 本地运行

```bash
# 安装依赖
pip install -r requirements.txt

# 加载题库（首次运行）
python expand_math.py      # 数学题库
python expand_science.py   # 理化题库

# 启动服务
python app.py
```

访问 http://localhost:5005

### Docker 部署

```bash
# Docker Compose 一键启动
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止
docker-compose down
```

SQLite 数据库通过 volume 挂载到 `./data` 目录，容器重建不会丢失数据。

### 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `FLASK_ENV` | 运行环境，设为 `production` 关闭 debug | (空) |

## 项目结构

```
.
├── app.py              # Flask 主程序（路由 + 数据库）
├── ai_engine.py        # AI 智能组卷引擎
├── learning_path.py    # 自适应学习路径引擎
├── crawler.py          # 试卷爬虫系统
├── expand_math.py      # 数学题库扩充脚本
├── expand_science.py   # 理化题库扩充脚本
├── requirements.txt    # Python 依赖
├── Dockerfile          # Docker 构建文件
├── docker-compose.yml  # Docker Compose 配置
├── nginx.conf          # Nginx 反向代理配置
├── templates/          # Jinja2 模板
│   ├── index.html      # 首页 -- 组卷配置
│   ├── exam.html       # 在线答题页面
│   ├── result.html     # 答题结果报告
│   ├── history.html    # 历史记录页面
│   ├── login.html      # 登录页面
│   ├── register.html   # 注册页面
│   ├── challenge.html  # 挑战模式页面
│   └── learning_path.html  # 学习路径页面
└── static/
    ├── css/style.css   # 样式文件
    └── js/main.js      # 交互脚本
```

## API 文档

### 公开接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| GET | `/` | 首页 |
| GET | `/api/subjects` | 获取学科列表 |
| GET | `/api/stats` | 题库统计信息 |

### 认证接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/register` | 注册（username, password） |
| POST | `/api/login` | 登录（username, password） |
| POST | `/api/logout` | 退出登录 |
| GET | `/api/me` | 当前用户信息 |

### 考试接口（需登录）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/generate-exam` | 生成试卷 |
| POST | `/api/submit-exam` | 提交答卷 |
| GET | `/api/history` | 考试历史记录 |
| GET | `/api/knowledge-stats` | 知识点掌握统计 |

### 组卷模式（mode 参数）

| 模式 | 说明 |
|------|------|
| `random` | 随机组卷（默认） |
| `balanced` | AI 知识点均衡组卷 |
| `adaptive` | 根据历史成绩自适应调整难度 |
| `weakness` | 针对薄弱知识点强化组卷 |

### 挑战模式接口（需登录）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/challenge/create` | 创建挑战 |
| POST | `/api/challenge/join` | 加入挑战（通过挑战码） |
| POST | `/api/challenge/submit` | 提交挑战答卷 |
| GET | `/api/challenge/<id>/leaderboard` | 挑战排行榜 |
| GET | `/api/challenge/<id>/status` | 挑战状态 |

### 学习路径接口（需登录）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/mastery` | 知识点掌握度分析 |
| GET | `/api/learning-path` | 个性化学习计划 |
| GET | `/api/recommendation` | 下次考试推荐 |

## 题库

已内置 200+ 真题题库，覆盖：

- **数学** -- 函数、数列、三角函数、立体几何、导数、向量、概率统计、解析几何
- **物理** -- 力学、电磁学、运动学、能量守恒、光学、原子物理
- **化学** -- 元素周期表、有机化学、化学反应、电化学

题型包括选择题、填空题、解答题，难度分为简单/中等/困难三级。

### 扩充题库

```bash
python expand_math.py      # 扩充数学题库
python expand_science.py   # 扩充理化题库
python crawler.py          # 运行爬虫扩充题库
```

## 使用流程

1. 注册账号并登录
2. 选择学科、难度、题目数量和组卷模式
3. AI 算法自动生成试卷
4. 在线答题（计时）
5. 即时评分 + 错题解析
6. 查看学习路径和薄弱点分析

## 技术栈

- **后端** -- Flask + SQLite + Flask-Login
- **前端** -- Jinja2 模板 + Tailwind CSS + 原生 JavaScript
- **AI 引擎** -- 知识点覆盖算法 + Jaccard 相似度去重 + 自适应难度调整
- **部署** -- Docker + Nginx 反向代理

## License

MIT
