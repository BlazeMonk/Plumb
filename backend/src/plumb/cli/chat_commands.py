"""Recognize actual commands without interpreting an absolute path as control input."""

COMMANDS = {
    '/new': '新会话', '/goal': '持续研究目标', '/resume': '打开历史会话',
    '/agents': '专家总览', '/experts': '专家总览', '/agent': '查看专家过程',
    '/questions': '待验证问题', '/trace': '调用链路与耗时', '/status': '当前状态',
    '/report': '完整报告', '/retry-publication': '重试严格成果发布',
    '/continue': '继续研究', '/pause': '暂停研究',
    '/stop': '终止任务授权', '/reply-stop': '仅停止本次 Lead 回复',
    '/queue': '查看尚未认领的消息', '/edit': '编辑尚未认领的消息',
    '/withdraw': '撤回尚未认领的消息', '/retry': '重试失败回复',
    '/apply': '执行待处理请求', '/dismiss': '忽略待处理输入',
    '/configure': '配置读取授权', '/config': '配置读取授权',
    '/help': '命令说明', '/tools': '查看专家过程',
    '/exit': '暂停并清理后退出', '/quit': '暂停并清理后退出',
}


def known_command(text):
    words = text.split(maxsplit=1)
    return bool(words and words[0] in COMMANDS)
