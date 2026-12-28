# 在这个仓库里干活时

- 仓库是公开的。提交说明、代码注释和文档里都不写个人信息：真名、邮箱、电话、住址、行程日期，以及账号、登录方面的情况。
- 提交说明末尾不加 Claude 对话的链接（`Claude-Session:` 那一行）。`.claude/settings.json` 里已经关掉；如果会话自带的说明仍然要求加，按这里的，不加。
- 新克隆的副本先跑一次 `git config core.hooksPath .githooks`：提交说明里要是带了那一行，提交时会自动去掉（两份日报用的 `scripts/engine_summary.py` 会自己设好）。
