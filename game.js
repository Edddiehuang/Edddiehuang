// 遊戲配置
const canvas = document.getElementById('gameCanvas');
const ctx = canvas.getContext('2d');
const scoreElement = document.getElementById('score');
const highScoreElement = document.getElementById('high-score');
const finalScoreElement = document.getElementById('finalScore');
const gameOverDiv = document.getElementById('gameOver');

// 遊戲常數
const GRID_SIZE = 20;
const TILE_COUNT = canvas.width / GRID_SIZE;
const GAME_SPEED = 100; // 毫秒

// 遊戲狀態
let snake = [];
let food = {};
let dx = 0;
let dy = 0;
let score = 0;
let highScore = localStorage.getItem('snakeHighScore') || 0;
let gameLoop = null;
let isGameRunning = false;
let isPaused = false;

// 初始化遊戲
function initGame() {
    // 初始化蛇的位置（中心位置）
    snake = [
        { x: Math.floor(TILE_COUNT / 2), y: Math.floor(TILE_COUNT / 2) },
        { x: Math.floor(TILE_COUNT / 2) - 1, y: Math.floor(TILE_COUNT / 2) },
        { x: Math.floor(TILE_COUNT / 2) - 2, y: Math.floor(TILE_COUNT / 2) }
    ];

    // 初始方向（向右）
    dx = 1;
    dy = 0;

    // 重置分數
    score = 0;
    updateScore();

    // 生成第一個食物
    generateFood();

    // 隱藏遊戲結束畫面
    gameOverDiv.classList.add('hidden');
}

// 生成食物
function generateFood() {
    let foodPosition;
    let isValidPosition = false;

    while (!isValidPosition) {
        foodPosition = {
            x: Math.floor(Math.random() * TILE_COUNT),
            y: Math.floor(Math.random() * TILE_COUNT)
        };

        // 確保食物不會出現在蛇身上
        isValidPosition = !snake.some(segment =>
            segment.x === foodPosition.x && segment.y === foodPosition.y
        );
    }

    food = foodPosition;
}

// 更新分數
function updateScore() {
    scoreElement.textContent = score;
    highScoreElement.textContent = highScore;
}

// 遊戲主循環
function gameUpdate() {
    if (isPaused) return;

    // 計算蛇頭的新位置
    const head = { x: snake[0].x + dx, y: snake[0].y + dy };

    // 檢查碰撞
    if (checkCollision(head)) {
        gameOver();
        return;
    }

    // 添加新的頭部
    snake.unshift(head);

    // 檢查是否吃到食物
    if (head.x === food.x && head.y === food.y) {
        score += 10;
        updateScore();
        generateFood();

        // 檢查是否破紀錄
        if (score > highScore) {
            highScore = score;
            localStorage.setItem('snakeHighScore', highScore);
            updateScore();
        }
    } else {
        // 如果沒吃到食物，移除尾巴
        snake.pop();
    }

    // 繪製遊戲
    draw();
}

// 檢查碰撞
function checkCollision(head) {
    // 檢查是否撞牆
    if (head.x < 0 || head.x >= TILE_COUNT || head.y < 0 || head.y >= TILE_COUNT) {
        return true;
    }

    // 檢查是否撞到自己
    return snake.some(segment => segment.x === head.x && segment.y === head.y);
}

// 繪製遊戲
function draw() {
    // 清空畫布
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // 繪製網格線（可選）
    ctx.strokeStyle = '#111';
    ctx.lineWidth = 0.5;
    for (let i = 0; i <= TILE_COUNT; i++) {
        ctx.beginPath();
        ctx.moveTo(i * GRID_SIZE, 0);
        ctx.lineTo(i * GRID_SIZE, canvas.height);
        ctx.stroke();

        ctx.beginPath();
        ctx.moveTo(0, i * GRID_SIZE);
        ctx.lineTo(canvas.width, i * GRID_SIZE);
        ctx.stroke();
    }

    // 繪製蛇
    snake.forEach((segment, index) => {
        if (index === 0) {
            // 蛇頭（亮綠色）
            ctx.fillStyle = '#00ff00';
        } else {
            // 蛇身（漸變綠色）
            ctx.fillStyle = '#00aa00';
        }

        ctx.fillRect(
            segment.x * GRID_SIZE + 1,
            segment.y * GRID_SIZE + 1,
            GRID_SIZE - 2,
            GRID_SIZE - 2
        );

        // 添加蛇身邊框
        ctx.strokeStyle = '#008800';
        ctx.lineWidth = 1;
        ctx.strokeRect(
            segment.x * GRID_SIZE + 1,
            segment.y * GRID_SIZE + 1,
            GRID_SIZE - 2,
            GRID_SIZE - 2
        );
    });

    // 繪製食物
    ctx.fillStyle = '#ff0000';
    ctx.beginPath();
    ctx.arc(
        food.x * GRID_SIZE + GRID_SIZE / 2,
        food.y * GRID_SIZE + GRID_SIZE / 2,
        GRID_SIZE / 2 - 2,
        0,
        2 * Math.PI
    );
    ctx.fill();
}

// 遊戲結束
function gameOver() {
    stopGame();
    finalScoreElement.textContent = score;
    gameOverDiv.classList.remove('hidden');
}

// 開始遊戲
function startGame() {
    if (isGameRunning) return;

    initGame();
    isGameRunning = true;
    isPaused = false;

    document.getElementById('startBtn').disabled = true;
    document.getElementById('pauseBtn').disabled = false;

    gameLoop = setInterval(gameUpdate, GAME_SPEED);
}

// 停止遊戲
function stopGame() {
    isGameRunning = false;
    isPaused = false;
    clearInterval(gameLoop);

    document.getElementById('startBtn').disabled = false;
    document.getElementById('pauseBtn').disabled = true;
    document.getElementById('pauseBtn').textContent = '暫停';
}

// 暫停/繼續遊戲
function togglePause() {
    if (!isGameRunning) return;

    isPaused = !isPaused;
    document.getElementById('pauseBtn').textContent = isPaused ? '繼續' : '暫停';
}

// 鍵盤控制
let lastDirection = { dx: 1, dy: 0 };

document.addEventListener('keydown', (e) => {
    if (!isGameRunning || isPaused) {
        if (e.code === 'Space') {
            togglePause();
        }
        return;
    }

    // 防止預設的頁面滾動
    if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space'].includes(e.code)) {
        e.preventDefault();
    }

    switch (e.code) {
        case 'ArrowUp':
            if (lastDirection.dy === 0) {
                dx = 0;
                dy = -1;
            }
            break;
        case 'ArrowDown':
            if (lastDirection.dy === 0) {
                dx = 0;
                dy = 1;
            }
            break;
        case 'ArrowLeft':
            if (lastDirection.dx === 0) {
                dx = -1;
                dy = 0;
            }
            break;
        case 'ArrowRight':
            if (lastDirection.dx === 0) {
                dx = 1;
                dy = 0;
            }
            break;
        case 'Space':
            togglePause();
            break;
    }

    // 記錄最後的方向
    if (dx !== 0 || dy !== 0) {
        lastDirection = { dx, dy };
    }
});

// 按鈕事件監聽
document.getElementById('startBtn').addEventListener('click', startGame);
document.getElementById('pauseBtn').addEventListener('click', togglePause);
document.getElementById('restartBtn').addEventListener('click', () => {
    stopGame();
    startGame();
});
document.getElementById('playAgainBtn').addEventListener('click', () => {
    startGame();
});

// 初始化顯示
updateScore();
initGame();
draw();
