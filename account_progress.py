"""Read-only platform chapter completion, without study/report/submit calls."""
from datetime import datetime, timezone
import hashlib


def collect(client, courses, username):
    report = {'account_id': hashlib.sha256(username.encode()).hexdigest()[:20],
              'account': username[:3] + '****' + username[-4:] if len(username) >= 8 else '已登录账号',
              'queried_at': datetime.now(timezone.utc).isoformat(), 'courses': []}
    for course in courses:
        row = {'courseId': str(course['courseId']), 'title': course['title']}
        try:
            points = client.get_course_point(course['courseId'], course['clazzId'], course['cpi'])['points']
            chapters = [{'title': p['title'], 'completed': bool(p.get('has_finished')), 'locked': bool(p.get('need_unlock'))} for p in points]
            done = sum(p['completed'] for p in chapters)
            row.update(chapters=chapters, chapter_total=len(chapters), chapter_completed=done,
                       chapter_remaining=len(chapters)-done, percent=round(done/len(chapters)*100) if chapters else None)
        except Exception:
            row['error'] = '平台章节读取失败，请重新查询'
        report['courses'].append(row)
    return report

