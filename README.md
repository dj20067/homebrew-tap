# Homebrew Tap of yeziyu

这是一个通用的 Homebrew Tap 软件源仓库。我开发的所有个人/企业高效命令行工具、AI 智能体洞察程序都会陆续发布在这里！

---

## 📦 已发布工具列表

### 1. `agent-insight` (智能体洞察系统)
*   **简介**：AI 智能体每日交互、算力吞吐（Tokens）与结对编程习惯分析系统。
*   **特色**：拥有极度精美的 24H 脑电波热力图、全套人机协作指标面板和 Bento 得分大卡。

---

## 🛠️ 本地安装与测试

如果您想在本地直接测试某个 Formula，可以使用本地路径直接进行安装：

```bash
# 本地测试一键安装 agent-insight
brew install --build-from-source /Users/yeziyu/Code/Workspace/homebrew-tap/Formula/agent-insight.rb

# 验证是否成功
agent-insight --help
```

---

## 🌍 如何发布到 GitHub

当您将此仓库推送到您的 GitHub `https://github.com/您的用户名/homebrew-tap` 之后：

### 第一步：推送代码
```bash
cd /Users/yeziyu/Code/Workspace/homebrew-tap
git init
git add .
git commit -m "Initialize generic homebrew-tap with agent-insight"
git branch -M main
git remote add origin https://github.com/您的用户名/homebrew-tap.git
git push -u origin main
```

### 第二步：修改 Formula 下载地址 (可选)
推送到云端后，您可以将 `Formula/agent-insight.rb` 中的本地 `url` 换成 GitHub 的线上 Tar 包地址：
```ruby
  url "https://github.com/您的用户名/homebrew-tap/raw/main/archive/agent-insight-2.0.0.tar.gz"
```

### 第三步：让全世界用户一键安装
对于任何苹果电脑用户，只要执行以下命令即可：

```bash
# 1. 订阅您的通用软件源（Brew 默认会将 yeziyu/tap 补全解析为 yeziyu/homebrew-tap）
brew tap 您的用户名/tap

# 2. 安装其中的工具
brew install agent-insight

# 3. 运行命令
agent-insight --days 14
```

---

## 📁 目录结构说明

```text
homebrew-tap/
├── Formula/
│   └── agent-insight.rb           # 智能体洞察系统 Formula
├── archive/
│   └── agent-insight-2.0.0.tar.gz # 打包好的发布包
├── analyze_conversations.py       # 本地脚本源码
└── README.md                      # 本 Tap 说明书
```
