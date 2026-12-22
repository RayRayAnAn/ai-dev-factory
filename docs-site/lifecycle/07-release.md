# 07 · 发布

- GitHub hosted Actions + native PR checks/rulesets；main protected
- remote SSH443（`ssh.github.com:443`）；浏览器github.com需梯子，api.github.com直连
- CI失败直接通知人工，不自动fix；T7 merge/deploy仍是owner闸门
- 公网演示若使用Serveo，URL含源IP且临时；正式上线前必须访问认证
