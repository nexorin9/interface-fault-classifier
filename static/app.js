// 状态管理
const state = {
    history: [],
    rules: [],
    currentResults: null,
    currentBatchResults: null,
    apiBase: '/api'
};

// 配置
const CONFIG = {
    maxHistory: 10,
    categoryNames: {
        'data_source': '数据源问题',
        'transmission': '传输问题',
        'receiver': '接收方问题',
        'config': '配置问题',
        'unknown': '未知'
    },
    sampleLogs: [
        'HL7: MSH|^~\\&|HIS|LIS||LIS||20240101120000||ORU^R01|MSG00001|P|2.5\nMSA|AR|MSG00001|MSH segment validation failed',
        'HTTP 503 Service Unavailable at /api/emr/patient',
        'ORA-00001: duplicate key value violates unique constraint',
        'Connection timeout: failed to connect to MQ broker at localhost:61616',
        'JSON parse error: unexpected character at position 42',
        'Authentication failed: Invalid token or token expired',
        'Database connection pool exhausted, max connections=50',
        'SSL handshake failed: certificate verify failed'
    ]
};

// DOM 元素
const elements = {
    logInput: document.getElementById('logInput'),
    classifyBtn: document.getElementById('classifyBtn'),
    clearBtn: document.getElementById('clearBtn'),
    loadSampleBtn: document.getElementById('loadSampleBtn'),
    minConfidence: document.getElementById('minConfidence'),
    outputFormat: document.getElementById('outputFormat'),
    resultSection: document.getElementById('resultSection'),
    resultContent: document.getElementById('resultContent'),
    batchSection: document.getElementById('batchSection'),
    batchContent: document.getElementById('batchContent'),
    batchCount: document.getElementById('batchCount'),
    historyList: document.getElementById('historyList'),
    clearHistoryBtn: document.getElementById('clearHistoryBtn'),
    rulesList: document.getElementById('rulesList'),
    rulesCategoryFilter: document.getElementById('rulesCategoryFilter'),
    copyResultBtn: document.getElementById('copyResultBtn'),
    copyBatchBtn: document.getElementById('copyBatchBtn'),
    toast: document.getElementById('toast')
};

// 工具函数
function showToast(message, type = 'info') {
    elements.toast.textContent = message;
    elements.toast.className = `toast show ${type}`;
    setTimeout(() => {
        elements.toast.className = 'toast';
    }, 3000);
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatTimestamp(timestamp) {
    const date = new Date(timestamp);
    return date.toLocaleString('zh-CN');
}

// API 调用
async function classifyLog(text, minConfidence = 0.0) {
    const response = await fetch(`${state.apiBase}/classify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, min_confidence: minConfidence })
    });

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.error || '归类失败');
    }

    return await response.json();
}

async function classifyBatch(logs, minConfidence = 0.0) {
    const response = await fetch(`${state.apiBase}/classify/batch`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ logs, min_confidence: minConfidence })
    });

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.error || '批量归类失败');
    }

    return await response.json();
}

async function fetchRules(category = null) {
    let url = `${state.apiBase}/rules`;
    if (category) {
        url += `?category=${category}`;
    }

    const response = await fetch(url);
    if (!response.ok) {
        throw new Error('获取规则列表失败');
    }

    return await response.json();
}

// 历史记录
function loadHistory() {
    try {
        const saved = localStorage.getItem('faultClassifierHistory');
        if (saved) {
            state.history = JSON.parse(saved);
        }
    } catch (e) {
        state.history = [];
    }
}

function saveHistory() {
    try {
        localStorage.setItem('faultClassifierHistory', JSON.stringify(state.history));
    } catch (e) {
        console.error('保存历史记录失败:', e);
    }
}

function addToHistory(input, result) {
    state.history.unshift({
        id: Date.now(),
        input,
        result,
        timestamp: new Date().toISOString()
    });

    if (state.history.length > CONFIG.maxHistory) {
        state.history = state.history.slice(0, CONFIG.maxHistory);
    }

    saveHistory();
    renderHistory();
}

function clearHistory() {
    state.history = [];
    saveHistory();
    renderHistory();
    showToast('历史记录已清空', 'success');
}

// 渲染函数
function renderResult(result, input, format = 'cli') {
    if (format === 'json') {
        return `<pre class="result-raw">${escapeHtml(JSON.stringify(result, null, 2))}</pre>`;
    }

    const categoryClass = `category-${result.category}`;
    const categoryName = CONFIG.categoryNames[result.category] || result.category;

    let html = `
        <div class="result-item">
            <span class="result-category ${categoryClass}">${escapeHtml(categoryName)}</span>
            <div class="result-input">${escapeHtml(input)}</div>
            <div class="result-details">
                <div class="result-detail-item">
                    <span class="label">置信度</span>
                    <span class="value">${(result.confidence * 100).toFixed(1)}%</span>
                </div>
                <div class="result-detail-item">
                    <span class="label">故障类别</span>
                    <span class="value">${escapeHtml(categoryName)}</span>
                </div>
    `;

    if (result.troubleshooting_order) {
        html += `
                <div class="result-detail-item">
                    <span class="label">排查顺序</span>
                    <span class="value">${result.troubleshooting_order}</span>
                </div>
        `;
    }

    html += `</div>`;

    if (result.matched_keywords && result.matched_keywords.length > 0) {
        html += `
            <div class="result-keywords">
                <span class="label">匹配关键词</span>
                <div class="keywords-tags">
                    ${result.matched_keywords.map(k => `<span class="keyword-tag">${escapeHtml(k)}</span>`).join('')}
                </div>
            </div>
        `;
    }

    if (result.recommended_action) {
        html += `
            <div class="result-troubleshooting">
                <strong>处理建议：</strong>${escapeHtml(result.recommended_action)}
            </div>
        `;
    }

    if (result.secondary_category && format === 'cli') {
        const secondaryName = CONFIG.categoryNames[result.secondary_category] || result.secondary_category;
        html += `
            <div class="result-secondary">
                次选类别：${secondaryName}（${(result.all_scores?.[result.secondary_category] || 0).toFixed(2)}分）
            </div>
        `;
    }

    html += `</div>`;

    return html;
}

function renderBatchResults(results, format = 'cli') {
    if (format === 'json') {
        return `<pre class="result-raw">${escapeHtml(JSON.stringify(results, null, 2))}</pre>`;
    }

    // 统计摘要
    const stats = {};
    const confidenceRanges = { high: 0, medium: 0, low: 0 };

    results.forEach(r => {
        const catName = CONFIG.categoryNames[r.category] || r.category;
        stats[catName] = (stats[catName] || 0) + 1;

        if (r.confidence >= 0.7) confidenceRanges.high++;
        else if (r.confidence >= 0.4) confidenceRanges.medium++;
        else confidenceRanges.low++;
    });

    let statsHtml = `
        <div class="stats-summary">
            <div class="stat-item">
                <div class="stat-value">${results.length}</div>
                <div class="stat-label">总条数</div>
            </div>
            <div class="stat-item">
                <div class="stat-value">${confidenceRanges.high}</div>
                <div class="stat-label">高置信度(≥70%)</div>
            </div>
            <div class="stat-item">
                <div class="stat-value">${confidenceRanges.medium}</div>
                <div class="stat-label">中置信度(40-70%)</div>
            </div>
            <div class="stat-item">
                <div class="stat-value">${confidenceRanges.low}</div>
                <div class="stat-label">低置信度(&lt;40%)</div>
            </div>
        </div>
    `;

    // 表格
    let tableHtml = `
        <table class="batch-table">
            <thead>
                <tr>
                    <th>序号</th>
                    <th>输入内容</th>
                    <th>分类结果</th>
                    <th>置信度</th>
                    <th>处理建议</th>
                </tr>
            </thead>
            <tbody>
    `;

    results.forEach((r, i) => {
        const categoryClass = `category-${r.category}`;
        const categoryName = CONFIG.categoryNames[r.category] || r.category;
        const inputPreview = r.input ? r.input.substring(0, 50) + (r.input.length > 50 ? '...' : '') : '-';

        tableHtml += `
            <tr>
                <td>${i + 1}</td>
                <td title="${escapeHtml(r.input || '')}">${escapeHtml(inputPreview)}</td>
                <td><span class="category-cell ${categoryClass}">${escapeHtml(categoryName)}</span></td>
                <td>${(r.confidence * 100).toFixed(1)}%</td>
                <td>${escapeHtml(r.recommended_action || '-')}</td>
            </tr>
        `;
    });

    tableHtml += '</tbody></table>';

    return statsHtml + tableHtml;
}

function renderHistory() {
    if (state.history.length === 0) {
        elements.historyList.innerHTML = '<p style="color: #64748b; text-align: center; padding: 20px;">暂无历史记录</p>';
        return;
    }

    elements.historyList.innerHTML = state.history.map(item => `
        <div class="history-item" data-id="${item.id}">
            <div class="history-input">${escapeHtml(item.input)}</div>
            <div class="history-result">
                <span class="result-category category-${item.result.category}">${CONFIG.categoryNames[item.result.category] || item.result.category}</span>
                <span>置信度: ${(item.result.confidence * 100).toFixed(1)}%</span>
                <span class="history-time">${formatTimestamp(item.timestamp)}</span>
            </div>
        </div>
    `).join('');

    // 点击历史项填充输入框
    elements.historyList.querySelectorAll('.history-item').forEach(el => {
        el.addEventListener('click', () => {
            const id = parseInt(el.dataset.id);
            const item = state.history.find(h => h.id === id);
            if (item) {
                elements.logInput.value = item.input;
                elements.resultSection.style.display = 'none';
                elements.batchSection.style.display = 'none';
            }
        });
    });
}

function renderRules(rules) {
    if (rules.length === 0) {
        elements.rulesList.innerHTML = '<p style="color: #64748b; text-align: center; padding: 20px;">暂无规则</p>';
        return;
    }

    elements.rulesList.innerHTML = rules.map(rule => {
        const categoryName = CONFIG.categoryNames[rule.category] || rule.category;
        const patterns = Array.isArray(rule.patterns) ? rule.patterns : [rule.patterns];

        return `
            <div class="rule-item">
                <span class="result-category category-${rule.category}">${escapeHtml(categoryName)}</span>
                <div class="rule-patterns">${patterns.map(p => escapeHtml(p)).join('<br>')}</div>
                <div class="rule-meta">
                    <span>权重: ${rule.weight}</span>
                    <span>优先级: ${rule.priority || 1}</span>
                    <span>排查顺序: ${rule.troubleshooting_order || '-'}</span>
                </div>
            </div>
        `;
    }).join('');
}

// 复制功能
async function copyToClipboard(text) {
    try {
        await navigator.clipboard.writeText(text);
        showToast('已复制到剪贴板', 'success');
    } catch (e) {
        // 降级方案
        const textarea = document.createElement('textarea');
        textarea.value = text;
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand('copy');
        document.body.removeChild(textarea);
        showToast('已复制到剪贴板', 'success');
    }
}

// 事件处理
async function handleClassify() {
    const input = elements.logInput.value.trim();
    if (!input) {
        showToast('请输入日志内容', 'error');
        return;
    }

    const minConfidence = parseFloat(elements.minConfidence.value) || 0.0;
    const format = elements.outputFormat.value;

    elements.classifyBtn.disabled = true;
    elements.classifyBtn.textContent = '归类中...';

    try {
        // 判断是单条还是批量
        const lines = input.split('\n').filter(l => l.trim());
        let results;

        if (lines.length > 1) {
            // 批量
            const response = await classifyBatch(lines, minConfidence);
            results = response.results;
            state.currentBatchResults = results;
            state.currentResults = null;

            elements.batchCount.textContent = results.length;
            elements.batchContent.innerHTML = renderBatchResults(results, format);
            elements.batchSection.style.display = 'block';
            elements.resultSection.style.display = 'none';

            // 添加到历史
            results.forEach((r, i) => {
                addToHistory(lines[i], r);
            });

            showToast(`批量归类完成，共 ${results.length} 条`, 'success');
        } else {
            // 单条
            const result = await classifySingleWithRetry(input, minConfidence);
            state.currentResults = result;
            state.currentBatchResults = null;

            elements.resultContent.innerHTML = renderResult(result, input, format);
            elements.resultSection.style.display = 'block';
            elements.batchSection.style.display = 'none';

            // 添加到历史
            addToHistory(input, result);

            showToast('归类完成', 'success');
        }
    } catch (e) {
        showToast(e.message || '归类失败', 'error');
    } finally {
        elements.classifyBtn.disabled = false;
        elements.classifyBtn.textContent = '🔍 归类';
    }
}

async function classifySingleWithRetry(text, minConfidence, retries = 3) {
    for (let i = 0; i < retries; i++) {
        try {
            return await classifyLog(text, minConfidence);
        } catch (e) {
            if (i === retries - 1) throw e;
            await new Promise(r => setTimeout(r => r(), 500));
        }
    }
}

function handleClear() {
    elements.logInput.value = '';
    elements.resultSection.style.display = 'none';
    elements.batchSection.style.display = 'none';
    state.currentResults = null;
    state.currentBatchResults = null;
}

function handleLoadSample() {
    const sample = CONFIG.sampleLogs[Math.floor(Math.random() * CONFIG.sampleLogs.length)];
    elements.logInput.value = sample;
    showToast('已加载示例日志', 'success');
}

function handleRulesFilter() {
    const category = elements.rulesCategoryFilter.value;
    loadRules(category);
}

async function loadRules(category = null) {
    try {
        const data = await fetchRules(category);
        renderRules(data.rules || []);
    } catch (e) {
        showToast('加载规则失败', 'error');
    }
}

// 初始化
async function init() {
    // 加载历史
    loadHistory();
    renderHistory();

    // 加载规则
    await loadRules();

    // 绑定事件
    elements.classifyBtn.addEventListener('click', handleClassify);
    elements.clearBtn.addEventListener('click', handleClear);
    elements.loadSampleBtn.addEventListener('click', handleLoadSample);
    elements.clearHistoryBtn.addEventListener('click', clearHistory);
    elements.rulesCategoryFilter.addEventListener('change', handleRulesFilter);

    // 复制按钮
    elements.copyResultBtn.addEventListener('click', () => {
        if (state.currentResults) {
            const format = elements.outputFormat.value;
            if (format === 'json') {
                copyToClipboard(JSON.stringify(state.currentResults, null, 2));
            } else if (format === 'markdown') {
                const r = state.currentResults;
                const md = `| 项目 | 值 |\n|---|---|\n| 类别 | ${r.category} |\n| 置信度 | ${(r.confidence * 100).toFixed(1)}% |\n| 关键词 | ${(r.matched_keywords || []).join(', ')} |\n| 处理建议 | ${r.recommended_action || '-'} |`;
                copyToClipboard(md);
            } else {
                copyToClipboard(JSON.stringify(state.currentResults, null, 2));
            }
        }
    });

    elements.copyBatchBtn.addEventListener('click', () => {
        if (state.currentBatchResults) {
            const format = elements.outputFormat.value;
            if (format === 'json') {
                copyToClipboard(JSON.stringify(state.currentBatchResults, null, 2));
            } else {
                copyToClipboard(JSON.stringify(state.currentBatchResults, null, 2));
            }
        }
    });

    // 回车提交（单行输入时）
    elements.logInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey && elements.logInput.value.split('\n').length === 1) {
            e.preventDefault();
            handleClassify();
        }
    });

    // 健康检查
    try {
        const response = await fetch(`${state.apiBase}/health`);
        if (!response.ok) {
            showToast('API 服务可能未启动', 'error');
        }
    } catch (e) {
        showToast('无法连接到 API 服务，请确保 Flask 服务已启动', 'error');
    }
}

// 启动
document.addEventListener('DOMContentLoaded', init);
