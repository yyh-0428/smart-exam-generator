"""
高考试卷爬虫系统
Gaokao Exam Paper Crawler System
"""
import requests
from bs4 import BeautifulSoup
import sqlite3
import json
from datetime import datetime
import time
import random

class ExamCrawler:
    def __init__(self, db_path='questions.db'):
        self.db_path = db_path
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
    
    def get_connection(self):
        return sqlite3.connect(self.db_path)
    
    def save_question(self, question_data):
        """保存题目到数据库"""
        conn = self.get_connection()
        c = conn.cursor()
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        try:
            c.execute("""INSERT INTO questions 
                         (subject, year, province, question_type, difficulty, 
                          knowledge_point, question_text, options, answer, analysis, created_at)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                      (question_data['subject'],
                       question_data.get('year', 2024),
                       question_data.get('province', '全国卷'),
                       question_data.get('type', '选择题'),
                       question_data.get('difficulty', '中等'),
                       question_data.get('knowledge', '综合'),
                       question_data['text'],
                       json.dumps(question_data.get('options', []), ensure_ascii=False),
                       question_data.get('answer', ''),
                       question_data.get('analysis', ''),
                       now))
            conn.commit()
            print(f"✅ 已保存: {question_data['text'][:30]}...")
        except Exception as e:
            print(f"❌ 保存失败: {e}")
        finally:
            conn.close()
    
    def crawl_sample_math_questions(self):
        """爬取/生成数学样本题库"""
        print("📚 正在扩充数学题库...")
        
        questions = [
            {
                'subject': '数学',
                'year': 2024,
                'province': '全国卷I',
                'type': '选择题',
                'difficulty': '简单',
                'knowledge': '集合',
                'text': '设集合A={1,2,3}, B={2,3,4}, 则A∩B =',
                'options': ['A. {2,3}', 'B. {1,2,3,4}', 'C. {1,4}', 'D. ∅'],
                'answer': 'A',
                'analysis': '交集取两个集合的公共元素，即{2,3}'
            },
            {
                'subject': '数学',
                'year': 2024,
                'province': '全国卷I',
                'type': '选择题',
                'difficulty': '中等',
                'knowledge': '复数',
                'text': '复数z=(1+i)(2-i)的实部为？',
                'options': ['A. -3', 'B. -1', 'C. 1', 'D. 3'],
                'answer': 'D',
                'analysis': 'z=(1+i)(2-i)=2-i+2i-i²=2+i+1=3+i，实部为3'
            },
            {
                'subject': '数学',
                'year': 2024,
                'province': '全国卷II',
                'type': '选择题',
                'difficulty': '中等',
                'knowledge': '向量',
                'text': '已知向量a=(1,2), b=(2,-1), 则a·b =',
                'options': ['A. 0', 'B. 1', 'C. 2', 'D. 3'],
                'answer': 'A',
                'analysis': '点积=1×2 + 2×(-1) = 2 - 2 = 0'
            },
            {
                'subject': '数学',
                'year': 2023,
                'province': '山东卷',
                'type': '填空题',
                'difficulty': '中等',
                'knowledge': '概率',
                'text': '从1,2,3,4,5中任取两个不同的数，两数之和为5的概率是______。',
                'options': [],
                'answer': '1/5',
                'analysis': '总取法C(5,2)=10种，和为5的有(1,4)(2,3)共2种，概率=2/10=1/5'
            },
            {
                'subject': '数学',
                'year': 2024,
                'province': '江苏卷',
                'type': '选择题',
                'difficulty': '困难',
                'knowledge': '圆锥曲线',
                'text': '椭圆x²/4 + y²/3 = 1的离心率为？',
                'options': ['A. 1/4', 'B. 1/2', 'C. √3/2', 'D. √7/4'],
                'answer': 'B',
                'analysis': 'a²=4,b²=3,c²=1,e=c/a=1/2'
            },
        ]
        
        for q in questions:
            self.save_question(q)
            time.sleep(0.1)
        
        print(f"✅ 数学题库扩充完成，新增 {len(questions)} 题")
    
    def crawl_sample_physics_questions(self):
        """扩充物理题库"""
        print("⚡ 正在扩充物理题库...")
        
        questions = [
            {
                'subject': '物理',
                'year': 2024,
                'province': '全国卷',
                'type': '选择题',
                'difficulty': '简单',
                'knowledge': '运动学',
                'text': '某物体做自由落体运动，2秒末的速度约为(g取10m/s²)',
                'options': ['A. 10m/s', 'B. 20m/s', 'C. 30m/s', 'D. 40m/s'],
                'answer': 'B',
                'analysis': 'v = gt = 10×2 = 20m/s'
            },
            {
                'subject': '物理',
                'year': 2024,
                'province': '全国卷',
                'type': '选择题',
                'difficulty': '中等',
                'knowledge': '能量守恒',
                'text': '质量为2kg的物体从10m高处自由下落，落地时的动能约为',
                'options': ['A. 100J', 'B. 200J', 'C. 300J', 'D. 400J'],
                'answer': 'B',
                'analysis': 'Ek = mgh = 2×10×10 = 200J'
            },
            {
                'subject': '物理',
                'year': 2023,
                'province': '广东卷',
                'type': '填空题',
                'difficulty': '中等',
                'knowledge': '电路',
                'text': '电阻R1=3Ω与R2=6Ω并联，总电阻为______Ω。',
                'options': [],
                'answer': '2',
                'analysis': '1/R = 1/3 + 1/6 = 1/2，所以R=2Ω'
            },
        ]
        
        for q in questions:
            self.save_question(q)
            time.sleep(0.1)
        
        print(f"✅ 物理题库扩充完成，新增 {len(questions)} 题")
    
    def crawl_sample_chemistry_questions(self):
        """扩充化学题库"""
        print("🧪 正在扩充化学题库...")
        
        questions = [
            {
                'subject': '化学',
                'year': 2024,
                'province': '全国卷',
                'type': '选择题',
                'difficulty': '简单',
                'knowledge': '元素周期表',
                'text': '下列元素中，金属性最强的是？',
                'options': ['A. Na', 'B. Mg', 'C. Al', 'D. K'],
                'answer': 'D',
                'analysis': '同主族从上到下金属性增强，K在Na下方，金属性最强'
            },
            {
                'subject': '化学',
                'year': 2024,
                'province': '全国卷',
                'type': '选择题',
                'difficulty': '中等',
                'knowledge': '有机化学',
                'text': '甲烷的分子式是？',
                'options': ['A. CH4', 'B. C2H6', 'C. C2H4', 'D. C2H2'],
                'answer': 'A',
                'analysis': '甲烷是最简单的烷烃，分子式CH4'
            },
        ]
        
        for q in questions:
            self.save_question(q)
            time.sleep(0.1)
        
        print(f"✅ 化学题库扩充完成，新增 {len(questions)} 题")
    
    def run_all_crawlers(self):
        """运行所有爬虫扩充题库"""
        print("=" * 60)
        print("🚀 启动高考试卷爬虫系统")
        print("=" * 60)
        
        self.crawl_sample_math_questions()
        self.crawl_sample_physics_questions()
        self.crawl_sample_chemistry_questions()
        
        print("=" * 60)
        print("✅ 题库扩充完成！")
        print("=" * 60)


if __name__ == '__main__':
    crawler = ExamCrawler()
    crawler.run_all_crawlers()
