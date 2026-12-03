"""Interactive numbered course queue. Run: python course_queue.py"""
import configparser
from getpass import getpass

from main import init_chaoxing, process_course
from api.notification import Notification


def select_courses(courses, value):
    indices = [int(x.strip()) for x in value.replace('，', ',').split(',') if x.strip()]
    if not indices or any(i < 1 or i > len(courses) for i in indices):
        raise ValueError('请输入列表中的序号，用逗号分隔')
    return [courses[i - 1] for i in dict.fromkeys(indices)]


def main():
    config = configparser.ConfigParser()
    config.read('config.ini', encoding='utf-8')
    tiku = dict(config.items('tiku')) if config.has_section('tiku') else {}
    common = dict(username=input('学习通账号：').strip(), password=getpass('密码：'),
                  speed=1.0, jobs=1, notopen_action='continue')
    client = init_chaoxing(common, tiku)
    state = client.login(login_with_cookies=False)
    if not state['status']:
        raise RuntimeError(state['msg'])
    courses = client.get_course_list()
    for i, course in enumerate(courses, 1):
        print(f"{i}. {course['title']} | ID: {course['courseId']}")
    if not courses:
        print('未查询到课程')
        return
    while True:
        try:
            selected = select_courses(courses, input('选择课程序号（如 3,1,2，按此顺序执行）：'))
            break
        except ValueError as exc:
            print(exc)
    mode = input('模式：1 仅视频 / 2 仅章节测试 / 3 两者一起：').strip()
    if mode not in {'1', '2', '3'}:
        raise ValueError('模式必须为 1、2 或 3')
    if mode != '1':
        submit = input('测试：1 暂存答案 / 2 正式提交：').strip()
        if submit not in {'1', '2'}:
            raise ValueError('提交方式必须为 1 或 2')
        client.tiku.SUBMIT = submit == '2'
    original = client.get_job_list

    def filtered_jobs(*args, **kwargs):
        jobs, info = original(*args, **kwargs)
        allowed = {'video'} if mode == '1' else {'workid'} if mode == '2' else {'video', 'workid'}
        return [job for job in jobs if job['type'] in allowed], info

    client.get_job_list = filtered_jobs
    notification = Notification()
    notification.config_set(dict(config.items('notification')) if config.has_section('notification') else {})
    notification = notification.get_notification_from_config()
    notification.init_notification()
    for i, course in enumerate(selected, 1):
        print(f"队列 {i}/{len(selected)}：{course['title']}")
        try:
            process_course(client, course, common)
        except Exception as exc:
            notification.send(f"课程 {course['title']} 异常：{exc}")
            print(f'异常，继续下一门：{exc}')
    notification.send('课程队列执行结束，请核对平台完成状态；暂存答案未正式提交。')


if __name__ == '__main__':
    main()

