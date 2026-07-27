# my_python_project

本项目以 [机械臂控制规划日志.md](./机械臂控制规划日志.md) 作为主要文档。

建议先阅读该文件，了解机械臂控制目标、执行规则、当前脚本状态和后续工作安排。

最新前端版本管理记录见 [第六次codex工作日志.md](./第六次codex工作日志.md)。

## 前端相关入口

当前 FR5 运动学前端已分为稳定版、第一次试验版和第二次大改试验版：

- 稳定版：`frontend_kinematics_work/kinematics_web`，地址 `http://127.0.0.1:8090/`
- 第一次试验版：`frontend_kinematics_work/kinematics_web_dev`，地址 `http://127.0.0.1:8091/`
- 第二次大改试验版：`frontend_kinematics_work/kinematics_web_8092`，地址 `http://127.0.0.1:8092/`

后续教学平台、学生模式、理论计算验证等较大改动优先修改 `8092`；`8091` 作为第一次试验版保留，`8090` 作为稳定版保留。

前端版本分工、仿真画面修复记录和启动注意事项见：

[frontend_kinematics_work/frontend_version_record.md](./frontend_kinematics_work/frontend_version_record.md)
