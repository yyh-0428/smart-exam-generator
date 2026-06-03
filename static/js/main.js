/*
智能高考组卷网 - 前端交互脚本
*/

// 加载统计数据
function loadStats() {
    fetch('/api/stats')
        .then(res => res.json())
        .then(data => {
            document.getElementById('totalQuestions').textContent = data.total_questions;
            document.getElementById('totalExams').textContent = data.total_exams;
        });
}

// 题目数量滑块
document.getElementById('numQuestions').addEventListener('input', function() {
    document.getElementById('numDisplay').textContent = this.value;
});

// 生成试卷
function generateExam() {
    const subject = document.getElementById('subjectSelect').value;
    const difficulty = document.getElementById('difficultySelect').value;
    const numQuestions = document.getElementById('numQuestions').value;

    const loading = document.getElementById('loading');
    const btn = document.getElementById('generateBtn');
    
    loading.style.display = 'block';
    btn.disabled = true;

    fetch('/api/generate-exam', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            subject: subject,
            difficulty: difficulty,
            num_questions: numQuestions
        })
    })
    .then(res => res.json())
    .then(data => {
        localStorage.setItem('currentExam', JSON.stringify(data));
        loading.style.display = 'none';
        btn.disabled = false;
        window.location.href = '/exam';
    })
    .catch(err => {
        loading.style.display = 'none';
        btn.disabled = false;
        alert('生成失败，请重试');
    });
}

// 页面加载
document.addEventListener('DOMContentLoaded', function() {
    loadStats();
});
