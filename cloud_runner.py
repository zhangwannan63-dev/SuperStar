"""Non-interactive Actions entry point. Credentials come from Secrets only."""
import json
import os
from pathlib import Path
from api.base import Chaoxing, Account
from api.answer import Tiku


def main():
    tiku = Tiku()
    tiku.DISABLE = True
    client = Chaoxing(account=Account(os.environ['CHAOXING_USERNAME'], os.environ['CHAOXING_PASSWORD']), tiku=tiku, query_delay=1)
    state = client.login(login_with_cookies=False)
    if not state['status']:
        raise RuntimeError('登录失败，请检查账号或验证码要求')
    courses = client.get_course_list()
    safe = [{'number': i, 'title': c['title'], 'courseId': str(c['courseId'])} for i, c in enumerate(courses, 1)]
    Path('cloud-result').mkdir(exist_ok=True)
    Path('cloud-result/courses.json').write_text(json.dumps(safe, ensure_ascii=False), encoding='utf-8')
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
        summary.write('## 课程查询结果\n\n|序号|课程|课程 ID|\n|---|---|---|\n')
        for c in safe:
            title = c['title'].replace('|', '／').replace('\n', ' ')
            summary.write(f"|{c['number']}|{title}|{c['courseId']}|\n")
    if os.environ.get('TASK_ACTION') == 'account_progress':
        from account_progress import collect
        report = collect(client, courses, os.environ['CHAOXING_USERNAME'])
        Path('cloud-result/account_progress.json').write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
            summary.write('\\n## 账号章节进度\\n')
            for row in report['courses']:
                summary.write(str(row.get('chapter_completed', '?')) + '/' + str(row.get('chapter_total', '?')) + ' 章节完成\\n')
        return
    if os.environ.get('TASK_ACTION', 'query') == 'query':
        return
    from main import process_job
    import configparser
    mode = os.environ['TASK_MODE']
    if mode not in {'video', 'test', 'both'}:
        raise ValueError('无效模式')
    if mode != 'video':
        config_text = os.environ.get('TIKU_CONFIG', '')
        if not config_text:
            raise ValueError('请先设置 TIKU_CONFIG Secret，内容为配置文件的 [tiku] 段')
        config = configparser.ConfigParser()
        config.read_string(config_text)
        tiku = Tiku()
        tiku.config_set(dict(config.items('tiku')))
        tiku = tiku.get_tiku_from_config()
        tiku.init_tiku()
        if tiku.DISABLE:
            raise ValueError('题库未启用')
        tiku.SUBMIT = os.environ.get('TASK_SUBMIT') == 'true'
        client.tiku = tiku
    ids = list(dict.fromkeys(x.strip() for x in os.environ['COURSE_IDS'].split(',') if x.strip()))
    by_id = {str(c['courseId']): c for c in courses}
    if not ids or any(i not in by_id for i in ids):
        raise ValueError('课程 ID 为空或不属于该账号，请重新查询')
    allowed = {'video'} if mode == 'video' else {'workid'} if mode == 'test' else {'video', 'workid'}
    from cloud_progress import Progress, install_video_progress
    progress = Progress()
    install_video_progress(progress)
    failures = 0
    completed = 0
    skipped = 0
    for index, cid in enumerate(ids, 1):
        course = by_id[cid]
        progress.update(state='running', course=course['title'], course_index=index, course_count=len(ids))
        print(f"队列 {index}/{len(ids)}：{course['title']}", flush=True)
        points = client.get_course_point(course['courseId'], course['clazzId'], course['cpi'])['points']
        for chapter_index, point in enumerate(points, 1):
            progress.update(chapter=point['title'], chapter_index=chapter_index, chapter_count=len(points), video_seconds=0, video_total=0)
            if point.get('has_finished'):
                skipped += 1
                progress.update(skipped=skipped)
                continue
            jobs, info = client.get_job_list(course, point)
            if info.get('notOpen'):
                print(f"未开放：{point['title']}", flush=True)
                continue
            for job in jobs:
                if job['type'] not in allowed:
                    continue
                progress.update(task_type=job['type'], video_seconds=0, video_total=0)
                print(f"执行 {point['title']} / {job['type']}", flush=True)
                try:
                    if process_job(client, course, job, info, 1.0).is_failure():
                        failures += 1
                    else:
                        completed += 1
                except Exception:
                    failures += 1
                    print('任务异常，请在平台核对该任务状态', flush=True)
                progress.update(completed=completed, failed=failures)
    progress.close('failed' if failures else 'completed')
    print(f'队列结束，失败 {failures} 项', flush=True)
    if failures:
        raise RuntimeError(f'{failures} 项任务失败')


if __name__ == '__main__':
    main()

