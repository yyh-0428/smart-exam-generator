"""
自适应学习路径引擎
Adaptive Learning Path Engine

Analyzes user performance and generates personalized study recommendations
based on exam history, knowledge point mastery, and prerequisite relationships.
"""
import sqlite3
import json
from collections import defaultdict
from datetime import datetime, timedelta


# Prerequisite chains: if a user is weak in the key, check the values as potential root causes
PREREQUISITE_MAP = {
    '导数应用': ['函数', '极限'],
    '导数': ['函数', '极限'],
    '立体几何': ['平面几何', '向量'],
    '解析几何': ['函数', '平面几何', '向量'],
    '数列': ['函数', '极限'],
    '概率统计': ['排列组合'],
    '三角函数': ['函数'],
    '向量': ['函数'],
    '电磁学': ['力学'],
    '电场': ['力学'],
    '磁场': ['力学', '电场'],
    '电磁感应': ['电磁学', '力学'],
    '光学': ['波'],
    '原子物理': ['波'],
}


class LearningPathEngine:
    def __init__(self, db_path='questions.db'):
        self.db_path = db_path

    def _get_connection(self):
        return sqlite3.connect(self.db_path)

    def _fetch_user_records(self, user_id):
        """Fetch all exam records for a user."""
        conn = self._get_connection()
        c = conn.cursor()
        c.execute(
            """SELECT exam_id, subject, score, total_questions, wrong_questions, created_at
               FROM user_records WHERE user_id = ? OR user_id IS NULL
               ORDER BY created_at ASC""",
            (user_id,),
        )
        records = []
        for row in c.fetchall():
            wq = row[4]
            if isinstance(wq, str):
                try:
                    wq = json.loads(wq)
                except (json.JSONDecodeError, TypeError):
                    wq = []
            records.append({
                'exam_id': row[0],
                'subject': row[1],
                'score': row[2],
                'total_questions': row[3],
                'wrong_questions': wq,
                'created_at': row[5],
            })
        conn.close()
        return records

    def _fetch_question_bank_stats(self):
        """Get total question count per knowledge point from the question bank."""
        conn = self._get_connection()
        c = conn.cursor()
        c.execute("SELECT knowledge_point, COUNT(*) FROM questions GROUP BY knowledge_point")
        stats = dict(c.fetchall())
        conn.close()
        return stats

    def analyze_mastery(self, user_id):
        """Analyze mastery level for each knowledge point.

        Returns: {knowledge_point: {mastery: 0-100, total: N, wrong: N, trend: 'up'/'down'/'stable'}}
        """
        records = self._fetch_user_records(user_id)
        if not records:
            return {}

        # Track per-KP stats with recency weighting
        # kp -> list of (is_wrong, timestamp) entries
        kp_events = defaultdict(list)

        for rec in records:
            wrong_kps = set()
            for item in (rec['wrong_questions'] or []):
                q = item.get('question', {}) if isinstance(item, dict) else {}
                kp = q.get('knowledge', '')
                if kp:
                    wrong_kps.add(kp)

            # We need to figure out which KPs were in this exam.
            # We can infer from wrong_questions + the question bank.
            # For each wrong KP, record a miss. For all KPs in the exam, record an attempt.
            # Since we don't store which KPs were in each exam directly,
            # we use wrong_questions to track failures and the question bank for totals.
            for kp in wrong_kps:
                kp_events[kp].append({'wrong': True, 'time': rec['created_at']})

        # Now build mastery per KP using wrong counts vs question bank totals
        bank_stats = self._fetch_question_bank_stats()
        mastery = {}

        # Also count how many times each KP appeared in exams (via wrong + correct inference)
        # We approximate: each exam that has any question from a KP counts as one encounter
        kp_encounters = defaultdict(int)
        kp_wrong_counts = defaultdict(int)

        for rec in records:
            seen_kps = set()
            for item in (rec['wrong_questions'] or []):
                q = item.get('question', {}) if isinstance(item, dict) else {}
                kp = q.get('knowledge', '')
                if kp:
                    seen_kps.add(kp)
                    kp_wrong_counts[kp] += 1
            for kp in seen_kps:
                kp_encounters[kp] += 1

        # For KPs that appear in the bank but user hasn't encountered, they get no data
        all_kps = set(bank_stats.keys()) | set(kp_encounters.keys())

        for kp in all_kps:
            total_encounters = kp_encounters.get(kp, 0)
            wrong = kp_wrong_counts.get(kp, 0)

            if total_encounters == 0:
                # Not yet encountered
                mastery[kp] = {
                    'mastery': -1,  # Unknown
                    'total': 0,
                    'wrong': 0,
                    'trend': 'stable',
                }
                continue

            # Compute mastery: (encounters - wrong) / encounters * 100
            correct = total_encounters - wrong
            raw_mastery = max(0, min(100, round(correct / total_encounters * 100)))

            # Apply recency weighting: recent performance matters more
            events = kp_events.get(kp, [])
            trend = self._compute_trend(events)

            # Adjust mastery toward trend
            if trend == 'up':
                adjusted = min(100, raw_mastery + 5)
            elif trend == 'down':
                adjusted = max(0, raw_mastery - 5)
            else:
                adjusted = raw_mastery

            mastery[kp] = {
                'mastery': adjusted,
                'total': total_encounters,
                'wrong': wrong,
                'trend': trend,
            }

        return mastery

    def _compute_trend(self, events):
        """Compute performance trend from a list of events."""
        if len(events) < 2:
            return 'stable'

        # Split into halves: compare recent vs older
        mid = len(events) // 2
        older = events[:mid]
        recent = events[mid:]

        older_wrong_rate = sum(1 for e in older if e['wrong']) / len(older) if older else 0
        recent_wrong_rate = sum(1 for e in recent if e['wrong']) / len(recent) if recent else 0

        diff = older_wrong_rate - recent_wrong_rate  # positive = improving
        if diff > 0.15:
            return 'up'
        elif diff < -0.15:
            return 'down'
        return 'stable'

    def get_weakness_chain(self, user_id):
        """Find knowledge points that are prerequisites for weak points.

        Returns ordered list of what to study first.
        """
        mastery = self.analyze_mastery(user_id)

        # Identify weak points (mastery < 60, with enough data)
        weak_points = [
            kp for kp, data in mastery.items()
            if data['mastery'] >= 0 and data['mastery'] < 60 and data['total'] >= 1
        ]

        if not weak_points:
            return []

        # Build prerequisite chain
        chain = []
        visited = set()

        def _add_prerequisites(kp):
            if kp in visited:
                return
            visited.add(kp)
            prereqs = PREREQUISITE_MAP.get(kp, [])
            for pre in prereqs:
                # Only add if the prerequisite is also weak or unknown
                pre_data = mastery.get(pre, {'mastery': -1})
                if pre_data['mastery'] < 70:
                    _add_prerequisites(pre)
            chain.append(kp)

        for wp in weak_points:
            _add_prerequisites(wp)

        # Remove duplicates while preserving order
        seen = set()
        ordered = []
        for kp in chain:
            if kp not in seen:
                seen.add(kp)
                ordered.append(kp)

        return ordered

    def generate_study_plan(self, user_id):
        """Generate a personalized study plan.

        Returns: {
            'priority_points': [...],
            'daily_goal': int,
            'estimated_days': int,
            'milestones': [...],
            'tips': [...]
        }
        """
        mastery = self.analyze_mastery(user_id)
        records = self._fetch_user_records(user_id)

        if not mastery or not records:
            return {
                'priority_points': [],
                'daily_goal': 5,
                'estimated_days': 0,
                'milestones': [],
                'tips': ['暂无考试记录，请先完成几套试卷，系统将根据你的表现生成个性化学习计划。'],
            }

        # Priority = low mastery * high frequency (more wrong = higher priority)
        priority_points = []
        for kp, data in mastery.items():
            if data['mastery'] < 0:
                continue  # Skip unknown
            # Priority score: lower mastery + more wrongs = higher priority
            urgency = (100 - data['mastery']) * (1 + data['wrong'] * 0.3)
            priority_points.append({
                'knowledge_point': kp,
                'mastery': data['mastery'],
                'total': data['total'],
                'wrong': data['wrong'],
                'trend': data['trend'],
                'urgency': round(urgency, 1),
            })

        priority_points.sort(key=lambda x: x['urgency'], reverse=True)

        # Calculate daily goal based on total weak points
        weak_count = sum(1 for p in priority_points if p['mastery'] < 60)
        avg_score = sum(r['score'] for r in records) / sum(r['total_questions'] for r in records) if records else 0.5

        if avg_score < 0.5:
            daily_goal = 8
        elif avg_score < 0.7:
            daily_goal = 10
        else:
            daily_goal = 12

        # Estimate days: each weak point needs ~3 practice sessions
        estimated_days = max(1, weak_count * 3) if weak_count > 0 else 7

        # Generate weekly milestones
        milestones = self._generate_milestones(priority_points, estimated_days)

        # Generate tips
        tips = self._generate_tips(mastery, records, priority_points)

        return {
            'priority_points': priority_points,
            'daily_goal': daily_goal,
            'estimated_days': estimated_days,
            'milestones': milestones,
            'tips': tips,
        }

    def _generate_milestones(self, priority_points, estimated_days):
        """Generate weekly milestones for the study plan."""
        milestones = []
        weeks = max(1, estimated_days // 7)

        weak_points = [p for p in priority_points if p['mastery'] < 60]
        if not weak_points:
            milestones.append({
                'week': 1,
                'goal': '巩固已掌握知识点，挑战更高难度题目',
                'target_mastery': 85,
            })
            return milestones

        # Distribute weak points across weeks
        per_week = max(1, len(weak_points) // weeks)
        for week_idx in range(weeks):
            start = week_idx * per_week
            end = start + per_week if week_idx < weeks - 1 else len(weak_points)
            week_points = weak_points[start:end]
            if not week_points:
                break

            names = [p['knowledge_point'] for p in week_points]
            target = 70 if week_idx < weeks - 1 else 75

            milestones.append({
                'week': week_idx + 1,
                'goal': '重点攻克：' + '、'.join(names),
                'target_mastery': target,
                'focus_count': len(week_points),
            })

        return milestones

    def _generate_tips(self, mastery, records, priority_points):
        """Generate personalized study tips based on performance patterns."""
        tips = []

        if not records:
            return tips

        # Overall performance
        total_questions = sum(r['total_questions'] for r in records)
        total_correct = sum(r['score'] for r in records)
        avg_pct = total_correct / total_questions * 100 if total_questions else 0

        # Tip based on overall level
        if avg_pct < 50:
            tips.append('你的整体正确率偏低（{:.0f}%），建议回归基础，先掌握核心概念再做题。'.format(avg_pct))
        elif avg_pct < 70:
            tips.append('基础尚可（正确率{:.0f}%），建议针对薄弱知识点进行专项训练。'.format(avg_pct))
        elif avg_pct < 85:
            tips.append('正确率良好（{:.0f}%），可以开始挑战中高难度题目，提升综合能力。'.format(avg_pct))
        else:
            tips.append('正确率优秀（{:.0f}%）！建议保持做题节奏，适当挑战压轴题。'.format(avg_pct))

        # Specific weak point tips
        weak_top3 = [p for p in priority_points if p['mastery'] < 60][:3]
        for p in weak_top3:
            kp = p['knowledge_point']
            m = p['mastery']
            if m < 30:
                tips.append('你的{}掌握度只有{}%，建议先系统复习该章节的基础知识，再做针对性练习。'.format(kp, m))
            elif m < 50:
                tips.append('你的{}掌握度为{}%，建议先复习{}相关公式和例题，再做专项训练。'.format(kp, m, kp))
            else:
                tips.append('你的{}掌握度为{}%，距离及格线不远，多做几道{}相关的中等难度题目即可突破。'.format(kp, m, kp))

        # Trend-based tips
        declining = [p for p in priority_points if p['trend'] == 'down' and p['mastery'] >= 0]
        if declining:
            names = [p['knowledge_point'] for p in declining[:2]]
            tips.append('注意：{}近期表现呈下降趋势，建议及时回顾复习，防止遗忘。'.format('、'.join(names)))

        improving = [p for p in priority_points if p['trend'] == 'up']
        if improving:
            names = [p['knowledge_point'] for p in improving[:2]]
            tips.append('{}近期进步明显，继续保持！可以适当增加难度。'.format('、'.join(names)))

        # Exam frequency tip
        if len(records) < 5:
            tips.append('考试次数较少，建议多做几套试卷，系统分析会更准确。')

        # Prerequisite chain tip
        chain = self.get_weakness_chain(
            records[0].get('user_id', 0) if records else 0
        )
        if len(chain) > 1:
            tips.append('发现知识点关联：建议先攻克"{}"，它是后续知识点的基础。'.format(chain[0]))

        return tips[:6]  # Cap at 6 tips

    def recommend_next_exam(self, user_id):
        """Recommend the next exam configuration.

        Returns: {subject, mode, num_questions, difficulty, focus_points}
        """
        mastery = self.analyze_mastery(user_id)
        records = self._fetch_user_records(user_id)

        if not records:
            return {
                'subject': '数学',
                'mode': 'balanced',
                'num_questions': 10,
                'difficulty': '全部',
                'focus_points': [],
                'reason': '欢迎开始第一次考试！系统将根据你的表现推荐后续学习路径。',
            }

        # Determine subject: use the one with most weak points
        subject_weakness = defaultdict(int)
        for kp, data in mastery.items():
            if data['mastery'] >= 0 and data['mastery'] < 60:
                subject_weakness[data.get('subject', '数学')] += 1

        # Get subject from recent records
        recent_subjects = [r['subject'] for r in records[-5:]]
        subject = max(set(recent_subjects), key=recent_subjects.count) if recent_subjects else '数学'

        # Determine mode and difficulty based on performance
        total_q = sum(r['total_questions'] for r in records[-5:])
        total_s = sum(r['score'] for r in records[-5:])
        avg_pct = total_s / total_q if total_q else 0.5

        weak_points = [
            kp for kp, data in mastery.items()
            if 0 <= data['mastery'] < 60
        ]

        if weak_points and len(records) >= 3:
            mode = 'weakness'
            difficulty = '简单'
            reason = '你有{}个薄弱知识点需要加强，建议先从简单题目开始巩固。'.format(len(weak_points))
        elif avg_pct > 0.8:
            mode = 'adaptive'
            difficulty = '困难'
            reason = '你的正确率很高，可以挑战更难的题目来进一步提升。'
        elif avg_pct < 0.5:
            mode = 'balanced'
            difficulty = '简单'
            reason = '建议先巩固基础，从均衡难度的试卷开始。'
        else:
            mode = 'adaptive'
            difficulty = '全部'
            reason = '系统将根据你的历史表现自适应调整题目难度。'

        # Determine question count
        if len(records) < 3:
            num_questions = 8
        elif avg_pct > 0.8:
            num_questions = 12
        else:
            num_questions = 10

        return {
            'subject': subject,
            'mode': mode,
            'num_questions': num_questions,
            'difficulty': difficulty,
            'focus_points': weak_points[:5],
            'reason': reason,
        }
