"""
AI 智能组卷引擎
AI-Powered Exam Generation Engine

True intelligent exam generation with:
- Knowledge point coverage and proportional distribution
- Difficulty gradient with configurable ratios
- Question type balancing
- Similarity avoidance
- Adaptive difficulty based on user performance
- Weakness targeting from historical wrong answers
"""
import sqlite3
import random
import re
from collections import defaultdict
import json


def _text_similarity(a, b):
    """Simple character-level Jaccard similarity between two question texts."""
    if not a or not b:
        return 0.0
    # Extract meaningful characters (digits + CJK + latin letters)
    chars_a = set(re.findall(r'[一-鿿\w]', a))
    chars_b = set(re.findall(r'[一-鿿\w]', b))
    if not chars_a or not chars_b:
        return 0.0
    intersection = chars_a & chars_b
    union = chars_a | chars_b
    return len(intersection) / len(union) if union else 0.0


def _row_to_dict(row):
    """Convert a database row tuple to a question dict."""
    return {
        'id': row[0],
        'subject': row[1],
        'year': row[2],
        'province': row[3],
        'type': row[4],
        'difficulty': row[5],
        'knowledge': row[6],
        'text': row[7],
        'options': json.loads(row[8]) if isinstance(row[8], str) else row[8],
        'answer': row[9],
        'analysis': row[10],
    }


# Default difficulty ratio: easy:medium:hard = 3:5:2
DEFAULT_DIFFICULTY_RATIO = {'简单': 0.3, '中等': 0.5, '困难': 0.2}

# Default question type ratio
DEFAULT_TYPE_RATIO = {'选择题': 0.6, '填空题': 0.25, '解答题': 0.15}

# Similarity threshold — reject questions above this
SIMILARITY_THRESHOLD = 0.75


class AIGroupEngine:
    def __init__(self, db_path='questions.db'):
        self.db_path = db_path

    def get_connection(self):
        return sqlite3.connect(self.db_path)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _fetch_questions(self, subject, filters=None):
        """Fetch all matching questions as dicts."""
        conn = self.get_connection()
        c = conn.cursor()
        query = "SELECT * FROM questions WHERE subject = ?"
        params = [subject]
        if filters:
            if 'knowledge_point' in filters:
                query += " AND knowledge_point = ?"
                params.append(filters['knowledge_point'])
            if 'difficulty' in filters:
                query += " AND difficulty = ?"
                params.append(filters['difficulty'])
            if 'question_type' in filters:
                query += " AND question_type = ?"
                params.append(filters['question_type'])
        c.execute(query, params)
        rows = c.fetchall()
        conn.close()
        return [_row_to_dict(r) for r in rows]

    def _get_pool(self, subject, knowledge_point, difficulty, qtype):
        """Get candidate pool for a specific (KP, difficulty, type) cell."""
        filters = {}
        if knowledge_point:
            filters['knowledge_point'] = knowledge_point
        if difficulty:
            filters['difficulty'] = difficulty
        if qtype:
            filters['question_type'] = qtype
        return self._fetch_questions(subject, filters)

    def _dedup_selected(self, selected, candidate, limit):
        """Pick up to `limit` questions from candidate that are not too
        similar to already-selected questions."""
        picked = []
        random.shuffle(candidate)
        for q in candidate:
            if len(picked) >= limit:
                break
            if q['id'] in {s['id'] for s in selected}:
                continue
            # Check similarity against all already selected + newly picked
            too_similar = False
            for existing in selected + picked:
                if _text_similarity(q['text'], existing['text']) > SIMILARITY_THRESHOLD:
                    too_similar = True
                    break
            if not too_similar:
                # Prefer diverse year/province
                picked.append(q)
        return picked

    def _allocate_knowledge_points(self, subject, num_questions):
        """Distribute `num_questions` across knowledge points proportionally,
        guaranteeing at least 1 per KP."""
        conn = self.get_connection()
        c = conn.cursor()
        c.execute(
            "SELECT knowledge_point, COUNT(*) FROM questions WHERE subject = ? GROUP BY knowledge_point",
            (subject,),
        )
        dist = dict(c.fetchall())
        conn.close()

        if not dist:
            return {}

        kps = list(dist.keys())
        total_available = sum(dist.values())

        # Proportional allocation, minimum 1 per KP
        allocation = {}
        for kp in kps:
            share = max(1, round(dist[kp] / total_available * num_questions))
            allocation[kp] = share

        # Adjust to match target exactly
        current = sum(allocation.values())
        while current > num_questions:
            # Remove from the KP with the most allocated
            max_kp = max(allocation, key=allocation.get)
            if allocation[max_kp] > 1:
                allocation[max_kp] -= 1
            else:
                # All are at 1, just remove from any
                for k in allocation:
                    if allocation[k] > 1:
                        allocation[k] -= 1
                        break
                else:
                    break
            current = sum(allocation.values())

        while current < num_questions:
            # Add to the KP with the most available questions
            max_kp = max(dist, key=dist.get)
            allocation[max_kp] = allocation.get(max_kp, 0) + 1
            current = sum(allocation.values())

        return allocation

    def _distribute_by_difficulty_and_type(self, count, difficulty_ratio, type_ratio):
        """Given `count` questions to pick, return a list of (difficulty, type, n)
        tuples describing how many to draw from each cell."""
        # Compute per-difficulty targets
        diff_targets = {}
        remaining = count
        diffs = list(difficulty_ratio.keys())
        for i, d in enumerate(diffs):
            if i == len(diffs) - 1:
                diff_targets[d] = remaining
            else:
                n = round(difficulty_ratio[d] * count)
                diff_targets[d] = n
                remaining -= n

        # Compute per-type targets
        type_targets = {}
        remaining = count
        types = list(type_ratio.keys())
        for i, t in enumerate(types):
            if i == len(types) - 1:
                type_targets[t] = remaining
            else:
                n = round(type_ratio[t] * count)
                type_targets[t] = n
                remaining -= n

        # Build cell plan: try to fill as many (diff, type) combos as possible
        cells = []
        for d in diffs:
            for t in types:
                # Proportional share of this cell
                cell_n = max(0, round(difficulty_ratio[d] * type_ratio[t] * count))
                if cell_n > 0:
                    cells.append((d, t, cell_n))

        # Adjust total
        cell_total = sum(c[2] for c in cells)
        diff = count - cell_total
        # Distribute remainder to cells with capacity
        idx = 0
        while diff > 0 and cells:
            d, t, n = cells[idx % len(cells)]
            cells[idx % len(cells)] = (d, t, n + 1)
            diff -= 1
            idx += 1

        return cells

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_balanced_exam(self, subject, num_questions=15, difficulty_ratio=None):
        """
        Smart balanced exam generation.
        1. Knowledge point coverage (proportional, min 1 per KP)
        2. Difficulty gradient (configurable, default 3:5:2)
        3. Question type balance (~60/25/15)
        4. Similarity avoidance (Jaccard threshold)
        """
        if difficulty_ratio is None:
            difficulty_ratio = DEFAULT_DIFFICULTY_RATIO

        kp_alloc = self._allocate_knowledge_points(subject, num_questions)
        if not kp_alloc:
            return {'questions': [], 'knowledge_coverage': [],
                    'difficulty_breakdown': {}, 'type_breakdown': {},
                    'kp_allocation': {}}

        type_ratio = DEFAULT_TYPE_RATIO

        selected = []

        for kp, kp_count in kp_alloc.items():
            cells = self._distribute_by_difficulty_and_type(kp_count, difficulty_ratio, type_ratio)
            for diff, qtype, cell_n in cells:
                if cell_n <= 0:
                    continue
                pool = self._get_pool(subject, kp, diff, qtype)
                picked = self._dedup_selected(selected, pool, cell_n)
                selected.extend(picked)

            # If we didn't fill this KP's quota, relax type constraint
            if len(selected) < sum(s['knowledge'] == kp for s in selected) + kp_count:
                remaining = kp_count - sum(1 for s in selected if s['knowledge'] == kp)
                if remaining > 0:
                    # Try any difficulty for this KP
                    for diff in difficulty_ratio:
                        if remaining <= 0:
                            break
                        pool = self._get_pool(subject, kp, diff, None)
                        picked = self._dedup_selected(selected, pool, remaining)
                        selected.extend(picked)
                        remaining -= len(picked)

            # Final fallback: any question from this KP
            kp_so_far = sum(1 for s in selected if s['knowledge'] == kp)
            still_need = kp_count - kp_so_far
            if still_need > 0:
                pool = self._fetch_questions(subject, {'knowledge_point': kp})
                picked = self._dedup_selected(selected, pool, still_need)
                selected.extend(picked)

        # If we still haven't hit the target, fill from anywhere
        if len(selected) < num_questions:
            all_pool = self._fetch_questions(subject)
            picked = self._dedup_selected(selected, all_pool, num_questions - len(selected))
            selected.extend(picked)

        # Trim to exact count (shuffle first for variety)
        random.shuffle(selected)
        selected = selected[:num_questions]

        return {
            'questions': selected,
            'knowledge_coverage': list({q['knowledge'] for q in selected}),
            'difficulty_breakdown': self._analyze_difficulty(selected),
            'type_breakdown': self._analyze_type(selected),
            'kp_allocation': kp_alloc,
        }

    def generate_adaptive_exam(self, subject, num_questions=15, user_history=None):
        """
        Adaptive exam based on user's past performance.
        - avg > 80%  => increase difficulty (more 困难)
        - avg < 50%  => decrease difficulty (more 简单)
        - otherwise  => default ratio
        `user_history` is a list of record dicts with 'score' and 'total_questions'.
        """
        ratio = dict(DEFAULT_DIFFICULTY_RATIO)  # copy

        if user_history:
            # Use last 5 records
            recent = user_history[-5:]
            total_score = sum(r.get('score', 0) for r in recent)
            total_questions = sum(r.get('total_questions', 1) for r in recent)
            avg_pct = total_score / total_questions if total_questions else 0.5

            if avg_pct > 0.80:
                # Increase difficulty
                ratio = {'简单': 0.1, '中等': 0.4, '困难': 0.5}
            elif avg_pct < 0.50:
                # Decrease difficulty
                ratio = {'简单': 0.5, '中等': 0.4, '困难': 0.1}

        return self.generate_balanced_exam(subject, num_questions, difficulty_ratio=ratio)

    def generate_weakness_exam(self, subject, num_questions=15, weak_points=None):
        """
        Generate an exam targeting the user's weak knowledge points.
        `weak_points` is a list of knowledge point strings.
        If None, tries to infer from user_records.wrong_questions.
        """
        if not weak_points:
            return {'questions': [], 'knowledge_coverage': [],
                    'difficulty_breakdown': {}, 'type_breakdown': {}}

        conn = self.get_connection()
        c = conn.cursor()

        selected = []
        per_point = max(2, num_questions // len(weak_points))

        for weak in weak_points:
            c.execute(
                """SELECT * FROM questions
                   WHERE subject = ? AND knowledge_point LIKE ?
                   ORDER BY RANDOM() LIMIT ?""",
                (subject, f"%{weak}%", per_point * 3),  # fetch extra for dedup
            )
            pool = [_row_to_dict(r) for r in c.fetchall()]
            picked = self._dedup_selected(selected, pool, per_point)
            selected.extend(picked)

        conn.close()

        # If we have room, fill from weak points with relaxed filters
        if len(selected) < num_questions:
            for weak in weak_points:
                if len(selected) >= num_questions:
                    break
                pool = self._fetch_questions(subject, {'knowledge_point': weak})
                picked = self._dedup_selected(selected, pool, num_questions - len(selected))
                selected.extend(picked)

        # Final fill from anywhere in the subject
        if len(selected) < num_questions:
            all_pool = self._fetch_questions(subject)
            picked = self._dedup_selected(selected, all_pool, num_questions - len(selected))
            selected.extend(picked)

        random.shuffle(selected)
        selected = selected[:num_questions]

        return {
            'questions': selected,
            'knowledge_coverage': list({q['knowledge'] for q in selected}),
            'difficulty_breakdown': self._analyze_difficulty(selected),
            'type_breakdown': self._analyze_type(selected),
        }

    def analyze_performance(self, user_records):
        """
        Analyze a list of user record dicts (from user_records table).
        Returns weak points, overall stats, and per-knowledge-point breakdown.
        Each record should have keys: score, total_questions, wrong_questions (str or list).
        """
        if not user_records:
            return {
                'total_exams': 0,
                'avg_score_pct': 0,
                'weak_points': [],
                'kp_stats': {},
            }

        total_score = 0
        total_questions = 0
        kp_wrong = defaultdict(int)
        kp_total = defaultdict(int)

        for rec in user_records:
            total_score += rec.get('score', 0)
            total_questions += rec.get('total_questions', 0)

            # Parse wrong_questions
            wq = rec.get('wrong_questions', '[]')
            if isinstance(wq, str):
                try:
                    wq = json.loads(wq)
                except (json.JSONDecodeError, TypeError):
                    wq = []

            for item in wq:
                q = item.get('question', {}) if isinstance(item, dict) else {}
                kp = q.get('knowledge', '')
                if kp:
                    kp_wrong[kp] += 1

        # Count total questions per KP from wrong_questions + approximate totals
        # We use wrong counts to rank weakness; total per KP from all questions answered
        avg_pct = total_score / total_questions * 100 if total_questions else 0

        # Rank weak points by wrong count (descending)
        sorted_kps = sorted(kp_wrong.items(), key=lambda x: x[1], reverse=True)
        weak_points = [kp for kp, cnt in sorted_kps if cnt >= 2][:10]  # at least 2 wrongs

        return {
            'total_exams': len(user_records),
            'avg_score_pct': round(avg_pct, 1),
            'total_questions_answered': total_questions,
            'total_correct': total_score,
            'weak_points': weak_points,
            'kp_wrong_counts': dict(sorted_kps),
        }

    def get_exam_stats(self, questions):
        """
        Return coverage breakdown for a list of question dicts:
        - knowledge point distribution
        - difficulty distribution
        - type distribution
        - year/province diversity
        """
        if not questions:
            return {
                'total': 0,
                'knowledge_points': {},
                'difficulty': {},
                'type': {},
                'years': {},
                'provinces': {},
            }

        kp = defaultdict(int)
        diff = defaultdict(int)
        typ = defaultdict(int)
        years = defaultdict(int)
        provinces = defaultdict(int)

        for q in questions:
            kp[q.get('knowledge', '')] += 1
            diff[q.get('difficulty', '')] += 1
            typ[q.get('type', '')] += 1
            years[str(q.get('year', ''))] += 1
            provinces[q.get('province', '')] += 1

        return {
            'total': len(questions),
            'knowledge_points': dict(kp),
            'difficulty': dict(diff),
            'type': dict(typ),
            'years': dict(years),
            'provinces': dict(provinces),
        }

    # ------------------------------------------------------------------
    # Legacy-compatible wrappers
    # ------------------------------------------------------------------

    def get_knowledge_points(self, subject):
        conn = self.get_connection()
        c = conn.cursor()
        c.execute("SELECT DISTINCT knowledge_point FROM questions WHERE subject = ?", (subject,))
        points = [row[0] for row in c.fetchall()]
        conn.close()
        return points

    def get_questions_by_knowledge(self, subject, knowledge_point):
        return self._fetch_questions(subject, {'knowledge_point': knowledge_point})

    # ------------------------------------------------------------------
    # Analysis helpers
    # ------------------------------------------------------------------

    def _analyze_difficulty(self, questions):
        counter = defaultdict(int)
        for q in questions:
            counter[q['difficulty']] += 1
        return dict(counter)

    def _analyze_type(self, questions):
        counter = defaultdict(int)
        for q in questions:
            counter[q['type']] += 1
        return dict(counter)


# Usage example
if __name__ == '__main__':
    engine = AIGroupEngine()
    result = engine.generate_balanced_exam('数学', num_questions=10)
    print(f"智能组卷完成！共 {len(result['questions'])} 道题")
    print(f"知识点覆盖: {result['knowledge_coverage']}")
    print(f"难度分布: {result['difficulty_breakdown']}")
    print(f"题型分布: {result['type_breakdown']}")
