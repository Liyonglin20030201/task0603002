# 团队知识库管理系统

基于 React + FastAPI + PostgreSQL 的全栈团队知识库管理平台。

## 功能模块

- **用户认证** - 注册、登录、JWT双令牌、密码修改
- **角色权限** - 工作空间级别的 Admin/Editor/Viewer 三级权限隔离
- **文件上传** - 本地存储，50MB大小限制，文件类型白名单校验
- **在线预览** - PDF直接预览，Word/PPT下载兜底，图片内联显示
- **知识分类标签** - 树形分类（无限层级）+ 灵活标签系统
- **全文搜索** - PostgreSQL中文分词，标题加权，高亮显示
- **多人协作编辑** - 文档锁机制（30分钟TTL），冲突检测，WebSocket实时通知
- **版本记录** - 每次保存自动存版，版本对比，一键回滚
- **评论通知** - 嵌套评论，@提及，实时通知推送
- **后台管理** - 用户管理，系统统计，审计日志

## 技术栈

| 层面 | 技术 |
|------|------|
| 前端 | React 18 + TypeScript + Vite 5 + Ant Design 5 |
| 编辑器 | Vditor (Markdown + WYSIWYG) |
| 状态管理 | Zustand |
| 后端 | FastAPI + SQLAlchemy 2.0 (async) |
| 数据库 | PostgreSQL 16 |
| 实时通信 | WebSocket (FastAPI原生) |
| 部署 | Docker Compose + Nginx |

## 快速开始

### 前置要求

- Docker & Docker Compose
- Node.js 18+ (本地开发)
- Python 3.11+ (本地开发)
- PostgreSQL 16 (或使用Docker)

### Docker 一键部署

```bash
# 复制环境变量
cp .env.example .env

# 修改 .env 中的密码和密钥（生产环境必须修改）
# 启动所有服务
docker-compose up -d

# 访问 http://localhost
```

### 本地开发

#### 后端

```bash
cd backend

# 创建虚拟环境
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

# 安装依赖
pip install -r requirements.txt

# 确保 PostgreSQL 运行中，创建数据库
# CREATE DATABASE knowledge_base;

# 运行数据库迁移
alembic upgrade head

# 启动开发服务器
uvicorn app.main:app --reload --port 8000
```

#### 前端

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器 (自动代理到后端8000端口)
npm run dev

# 访问 http://localhost:5173
```

### 运行测试

```bash
cd backend

# 创建测试数据库
# CREATE DATABASE knowledge_base_test;

# 运行测试
pytest -v
```

## 项目结构

```
├── docker-compose.yml      # Docker编排
├── .env.example            # 环境变量模板
├── frontend/               # React前端
│   ├── src/
│   │   ├── api/           # API请求封装
│   │   ├── components/    # 通用组件
│   │   ├── pages/         # 页面
│   │   ├── hooks/         # 自定义Hooks
│   │   ├── store/         # 状态管理
│   │   └── router/        # 路由
│   └── package.json
├── backend/                # FastAPI后端
│   ├── app/
│   │   ├── api/           # 路由端点
│   │   ├── models/        # 数据库模型
│   │   ├── schemas/       # 请求/响应模型
│   │   ├── core/          # 安全、异常
│   │   ├── ws/            # WebSocket
│   │   ├── config.py      # 配置
│   │   └── main.py        # 入口
│   ├── tests/             # 测试
│   ├── alembic/           # 数据库迁移
│   └── requirements.txt
└── deploy/                 # 部署配置
    ├── nginx/
    ├── postgres/
    └── Dockerfile.backend
```

## API 文档

启动后端后访问: http://localhost:8000/docs (Swagger UI)

## 核心设计

### 权限隔离

- 每个工作空间独立的成员角色
- Viewer: 只读访问
- Editor: 读写文档
- Admin: 管理工作空间（成员、设置）
- 超级管理员: 全局系统管理

### 编辑冲突处理

1. 用户点击"编辑"时获取文档锁（30分钟有效期）
2. 锁定期间其他用户看到"XXX正在编辑"提示
3. 保存时自动续期锁
4. 若发生版本冲突返回409，前端展示差异视图
5. 后台定期清理过期锁

### 文件预览策略

| 文件类型 | 预览方式 | 失败兜底 |
|---------|---------|---------|
| PDF | 浏览器内嵌iframe | 下载按钮 |
| 图片 | img标签直接显示 | 下载按钮 |
| Word/PPT | 提示下载 | 下载按钮 |
| 其他 | 不支持预览 | 下载按钮 |

### 上传限制

- 最大文件: 50MB（可配置）
- 允许类型: pdf, docx, pptx, xlsx, png, jpg, jpeg, gif, md, txt, zip
- 存储: 本地文件系统，UUID重命名防路径遍历

## 环境变量说明

| 变量 | 说明 | 默认值 |
|------|------|--------|
| DATABASE_URL | 数据库连接串 | postgresql+asyncpg://... |
| SECRET_KEY | JWT签名密钥 | (必须修改) |
| MAX_UPLOAD_SIZE | 最大上传字节 | 52428800 (50MB) |
| LOCK_TIMEOUT_MINUTES | 编辑锁超时(分钟) | 30 |
| UPLOAD_DIR | 文件存储路径 | ./uploads |
