// WebSocket connection
let ws;
const reconnectDelay = 3000;
let reconnectTimer = null;

// Rive Mascot states
let mascotRive = null;
let poseInput = null;
let visemeInput = null;
let lipsyncInterval = null;
const visemeCodes = ["sil", "PP", "aa", "ih", "oh", "ou", "FF", "SS", "nn", "DD", "kk", "RR"];

// UI Elements
const appContainer = document.getElementById("app");
const titleBar = document.getElementById("titleBar");
const orbOuter = document.getElementById("orbOuter");
const orbInner = document.getElementById("orbInner");
const stateLabel = document.getElementById("stateLabel");
const btnMic = document.getElementById("btnMic");
const btnStop = document.getElementById("btnStop");
const btnCamera = document.getElementById("btnCamera");
const gameModal = document.getElementById("gameModal");
const btnCloseGame = document.getElementById("btnCloseGame");
const gameCanvas = document.getElementById("gameCanvas");
const gameScoreVal = document.getElementById("gameScoreVal");
const fileStatusBox = document.getElementById("fileStatusBox");
const fileName = document.getElementById("fileName");
const fileType = document.getElementById("fileType");
const btnClearFile = document.getElementById("btnClearFile");
const transcriptContainer = document.getElementById("transcriptContainer");
const manualInput = document.getElementById("manualInput");
const btnSend = document.getElementById("btnSend");
const tabButtons = document.querySelectorAll(".tab-btn");
const tabContents = document.querySelectorAll(".tab-content");
const settingsForm = document.getElementById("settingsForm");
const sttEngine = document.getElementById("sttEngine");
const ttsEngine = document.getElementById("ttsEngine");
const ollamaModel = document.getElementById("ollamaModel");
const ttsVoice = document.getElementById("ttsVoice");
const ttsRate = document.getElementById("ttsRate");
const ttsRateValue = document.getElementById("ttsRateValue");
const systemPrompt = document.getElementById("systemPrompt");
const memoryList = document.getElementById("memoryList");
const btnClearMemories = document.getElementById("btnClearMemories");
const ollamaStatusDot = document.getElementById("ollamaStatusDot");
const ollamaStatusText = document.getElementById("ollamaStatusText");
const cpuUsageVal = document.getElementById("cpuUsageVal");
const cpuProgressBar = document.getElementById("cpuProgressBar");
const ramUsageVal = document.getElementById("ramUsageVal");
const ramProgressBar = document.getElementById("ramProgressBar");
const pulledModelsList = document.getElementById("pulledModelsList");
const logViewer = document.getElementById("logViewer");

// State trackers
let currentAssistantMsgBubble = null;
let currentPartialMsgBubble = null;
let appState = "idle"; // idle, listening, thinking, speaking

// Initialize Tab controls
tabButtons.forEach(btn => {
    btn.addEventListener("click", () => {
        const tabId = btn.getAttribute("data-tab");
        
        tabButtons.forEach(b => b.classList.remove("active"));
        tabContents.forEach(c => c.classList.remove("active"));
        
        btn.classList.add("active");
        document.getElementById(tabId).classList.add("active");
    });
});

// Update Rate slider label
ttsRate.addEventListener("input", () => {
    ttsRateValue.textContent = ttsRate.value;
});

// Windows controls (for PyWebView or browser mock)
document.getElementById("btnMinimize").addEventListener("click", () => {
    if (window.pywebview) {
        window.pywebview.api.minimize();
    } else {
        addLog("system", "Minimize window requested (Not running inside PyWebView).");
    }
});

document.getElementById("btnMaximize").addEventListener("click", () => {
    if (window.pywebview) {
        window.pywebview.api.maximize();
    } else {
        addLog("system", "Maximize window requested (Not running inside PyWebView).");
    }
});

document.getElementById("btnClose").addEventListener("click", () => {
    if (window.pywebview) {
        window.pywebview.api.close();
    } else {
        addLog("system", "Close window requested (Not running inside PyWebView).");
        if (confirm("Close application?")) {
            window.close();
        }
    }
});

// Connect WebSocket
function connect() {
    addLog("system", "Connecting to server...");
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const host = window.location.host || "localhost:8000";
    const wsUrl = `${protocol}//${host}/ws`;

    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        addLog("system", "Connected to assistant backend.");
        if (reconnectTimer) {
            clearTimeout(reconnectTimer);
            reconnectTimer = null;
        }
    };

    ws.onclose = () => {
        addLog("error", "Disconnected from backend. Retrying in 3 seconds...");
        updateState("idle");
        ollamaStatusDot.classList.remove("active");
        ollamaStatusText.textContent = "Disconnected";
        
        reconnectTimer = setTimeout(connect, reconnectDelay);
    };

    ws.onerror = (err) => {
        addLog("error", "WebSocket connection error.");
        console.error("WS Error:", err);
    };

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        handleServerMessage(msg);
    };
}

// Handle WebSocket messages
function handleServerMessage(msg) {
    switch (msg.type) {
        case "state":
            updateState(msg.state);
            break;
            
        case "partial_transcript":
            showPartialTranscript(msg.text);
            break;
            
        case "final_transcript":
            removePartialTranscript();
            addMessage("user", msg.text);
            break;
            
        case "assistant_start":
            currentAssistantMsgBubble = addMessage("assistant", "");
            break;
            
        case "assistant_token":
            if (currentAssistantMsgBubble) {
                // Strip bracket tags in real-time if they are complete
                const currentText = currentAssistantMsgBubble.querySelector(".msg-bubble").innerHTML;
                let newText = currentText + msg.token;
                currentAssistantMsgBubble.querySelector(".msg-bubble").innerHTML = newText;
                scrollToBottom();
            }
            break;
            
        case "assistant_final":
            if (currentAssistantMsgBubble) {
                // Final cleaning of the assistant response to strip action tags
                let finalClean = msg.text.replace(/\[ACTION:.*?\]/g, "");
                finalClean = finalClean.replace(/\[MEMORIZE:.*?\]/g, "");
                finalClean = finalClean.trim();
                
                if (!finalClean) {
                    // If the model only generated action tags, show an indicator
                    finalClean = "*(Command Executed)*";
                }
                
                currentAssistantMsgBubble.querySelector(".msg-bubble").textContent = "april@assistant:~$ " + finalClean;
                currentAssistantMsgBubble = null;
                scrollToBottom();
            }
            break;
            
        case "action_start":
            addLog("action", `Action starting: ${msg.action}`);
            if (poseInput) {
                const name = msg.action.toLowerCase();
                let actionPose = "thinking";
                if (name.includes("file_write") || name.includes("edit_file") || name.includes("write") || name.includes("create_file")) {
                    actionPose = "writing";
                } else if (name.includes("read") || name.includes("search") || name.includes("grep") || name.includes("find")) {
                    actionPose = "bookreading";
                } else if (name.includes("camera") || name.includes("screen") || name.includes("capture")) {
                    actionPose = "recording";
                }
                poseInput.value = actionPose;
            }
            break;
            
        case "action_complete":
            addLog("action", `Action complete: ${msg.action} -> ${msg.result}`);
            if (msg.action === "play_game") {
                launchSnakeGame();
            }
            updateMascotState(appState);
            break;
            
        case "log":
            addLog("system", msg.message);
            break;
            
        case "settings":
            populateSettings(msg.settings, msg.voices);
            break;
            
        case "memories":
            renderMemories(msg.memories);
            break;
            
        case "status":
            updateSystemStatus(msg);
            break;
            
        case "file_loaded":
            showFileStatus(msg.filename, msg.file_type);
            break;
            
        case "file_cleared":
            hideFileStatus();
            break;
            
        case "alert":
            alert(msg.message);
            break;
    }
}

// Send WS Message helper
function send(msg) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(msg));
    }
}

// Update State styling (Idle, Listening, Thinking, Speaking)
function updateState(state) {
    appState = state;
    appContainer.setAttribute("data-state", state);
    stateLabel.textContent = state;
    
    // Update theme hue variables based on state
    if (state === "idle") {
        appContainer.style.setProperty("--current-accent", "var(--accent-idle)");
        appContainer.style.setProperty("--current-accent-glow", "hsla(252, 85%, 65%, 0.35)");
    } else if (state === "listening") {
        appContainer.style.setProperty("--current-accent", "var(--accent-listening)");
        appContainer.style.setProperty("--current-accent-glow", "rgba(16, 185, 129, 0.35)");
        stateLabel.textContent = "Listening...";
    } else if (state === "thinking") {
        appContainer.style.setProperty("--current-accent", "var(--accent-thinking)");
        appContainer.style.setProperty("--current-accent-glow", "rgba(244, 63, 94, 0.35)");
        stateLabel.textContent = "Thinking...";
    } else if (state === "speaking") {
        appContainer.style.setProperty("--current-accent", "var(--accent-speaking)");
        appContainer.style.setProperty("--current-accent-glow", "rgba(245, 158, 11, 0.35)");
        stateLabel.textContent = "Speaking...";
    }
    
    updateMascotState(state);
}

// Event Listeners for Interaction
orbOuter.addEventListener("click", toggleListening);
btnMic.addEventListener("click", toggleListening);

btnStop.addEventListener("click", () => {
    send({ type: "stop_speaking" });
});

const btnSettingsToggle = document.getElementById("btnSettingsToggle");
const sidebarSection = document.querySelector(".sidebar-section");

btnSettingsToggle.addEventListener("click", () => {
    sidebarSection.classList.toggle("active");
    btnSettingsToggle.classList.toggle("active");
});

function toggleListening() {
    if (appState === "listening") {
        send({ type: "stop_listening" });
    } else {
        send({ type: "start_listening" });
    }
}

// Manual text input
btnSend.addEventListener("click", sendManualText);
manualInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
        sendManualText();
    }
});

function sendManualText() {
    const text = manualInput.value.strip ? manualInput.value.strip() : manualInput.value.trim();
    if (text) {
        send({ type: "user_text", text: text });
        manualInput.value = "";
    }
}

// File drop handling
window.addEventListener("dragover", (e) => {
    e.preventDefault();
});

window.addEventListener("drop", (e) => {
    e.preventDefault();
    const files = e.dataTransfer.files;
    if (files.length > 0) {
        const file = files[0];
        addLog("system", `File dropped: ${file.name} (reading content)...`);
        
        // Read file using standard HTML5 FileReader
        const reader = new FileReader();
        const ext = file.name.substring(file.name.lastIndexOf('.')).toLowerCase();
        
        if (ext === ".pdf" || ext === ".png" || ext === ".jpg" || ext === ".jpeg" || ext === ".webp") {
            // Read as data URL (base64) so Python can easily decode it
            reader.readAsDataURL(file);
            reader.onload = function (evt) {
                // Split off the metadata header (e.g. data:application/pdf;base64,)
                const dataUrl = evt.target.result;
                const base64Data = dataUrl.split(",")[1];
                send({
                    type: "drop_file_data",
                    filename: file.name,
                    content: base64Data,
                    file_type: ext === ".pdf" ? "pdf" : "image"
                });
            };
        } else {
            // Read as standard text
            reader.readAsText(file);
            reader.onload = function (evt) {
                send({
                    type: "drop_file_data",
                    filename: file.name,
                    content: evt.target.result,
                    file_type: "text"
                });
            };
        }
    }
});

btnClearFile.addEventListener("click", () => {
    send({ type: "clear_file" });
});

// Render file info
function showFileStatus(name, type) {
    fileName.textContent = name;
    fileType.textContent = `Attached ${type.toUpperCase()} context`;
    fileStatusBox.classList.add("active");
}

function hideFileStatus() {
    fileName.textContent = "No file loaded";
    fileType.textContent = "Drop a PDF, Image, or Code file";
    fileStatusBox.classList.remove("active");
}

// Chat UI Helpers
function addMessage(sender, text) {
    const msgDiv = document.createElement("div");
    msgDiv.className = `message ${sender}-msg`;
    if (sender === "partial") {
        msgDiv.className = "message partial-msg";
    }
    
    const bubbleDiv = document.createElement("div");
    bubbleDiv.className = "msg-bubble";
    
    let prefix = "";
    if (sender === "user") {
        prefix = "user@april:~$ ";
    } else if (sender === "assistant") {
        prefix = "april@assistant:~$ ";
    } else if (sender === "partial") {
        prefix = "user@april:~$ [transcribing] ";
    }
    
    bubbleDiv.textContent = prefix + text;
    
    msgDiv.appendChild(bubbleDiv);
    transcriptContainer.appendChild(msgDiv);
    scrollToBottom();
    return msgDiv;
}

function showPartialTranscript(text) {
    if (currentPartialMsgBubble) {
        currentPartialMsgBubble.querySelector(".msg-bubble").textContent = text;
    } else {
        currentPartialMsgBubble = addMessage("partial", text);
    }
}

function removePartialTranscript() {
    if (currentPartialMsgBubble) {
        currentPartialMsgBubble.remove();
        currentPartialMsgBubble = null;
    }
}

function scrollToBottom() {
    transcriptContainer.scrollTop = transcriptContainer.scrollHeight;
}

// Settings Tab Logic
settingsForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const settings = {
        stt_engine: sttEngine.value,
        tts_engine: ttsEngine.value,
        ollama_model: ollamaModel.value,
        tts_voice: ttsVoice.value,
        tts_rate: parseInt(ttsRate.value),
        system_prompt: systemPrompt.value
    };
    send({ type: "save_settings", settings: settings });
    addLog("system", "Saved configurations applied.");
});

// Auto-save and refresh voices dropdown when TTS engine changes
ttsEngine.addEventListener("change", () => {
    const settings = {
        stt_engine: sttEngine.value,
        tts_engine: ttsEngine.value,
        ollama_model: ollamaModel.value,
        tts_voice: "default", // reset to default to get safe initial voice for engine
        tts_rate: parseInt(ttsRate.value),
        system_prompt: systemPrompt.value
    };
    send({ type: "save_settings", settings: settings });
});

function populateSettings(settings, voices) {
    sttEngine.value = settings.stt_engine;
    ttsEngine.value = settings.tts_engine || "pyttsx3";
    systemPrompt.value = settings.system_prompt;
    ttsRate.value = settings.tts_rate;
    ttsRateValue.textContent = settings.tts_rate;

    // Populate Ollama models dropdown
    // Will merge with system status models when they arrive
    const currentModel = settings.ollama_model;
    
    // Populate voices dropdown
    // Clear and rebuild options
    ttsVoice.innerHTML = '<option value="default">Default System Voice</option>';
    if (voices) {
        voices.forEach(voice => {
            const option = document.createElement("option");
            option.value = voice.id;
            option.textContent = `${voice.name} (${voice.gender || "unknown"})`;
            if (voice.id === settings.tts_voice) {
                option.selected = true;
            }
            ttsVoice.appendChild(option);
        });
    }
}

// Memory Tab Logic
function renderMemories(memories) {
    if (!memories || memories.length === 0) {
        memoryList.innerHTML = '<div class="empty-state">No facts remembered yet. Share personal facts in conversation and I will automatically memorize them!</div>';
        return;
    }

    memoryList.innerHTML = "";
    memories.forEach(mem => {
        const id = mem[0];
        const fact = mem[1];
        
        const item = document.createElement("div");
        item.className = "memory-item";
        
        const text = document.createElement("div");
        text.className = "memory-text";
        text.textContent = fact;
        
        const delBtn = document.createElement("button");
        delBtn.className = "del-mem-btn";
        delBtn.innerHTML = "🗑️";
        delBtn.title = "Delete Memory";
        delBtn.addEventListener("click", () => {
            send({ type: "delete_memory", id: id });
        });
        
        item.appendChild(text);
        item.appendChild(delBtn);
        memoryList.appendChild(item);
    });
}

btnClearMemories.addEventListener("click", () => {
    if (confirm("Are you sure you want to delete all long term memories?")) {
        send({ type: "clear_memories" });
    }
});

// System Health Tab Logic
function updateSystemStatus(status) {
    // Ollama indicator
    if (status.ollama_running) {
        ollamaStatusDot.classList.add("active");
        ollamaStatusText.textContent = "Online";
    } else {
        ollamaStatusDot.classList.remove("active");
        ollamaStatusText.textContent = "Offline";
    }

    // Progress bars
    cpuUsageVal.textContent = `${status.cpu}%`;
    cpuProgressBar.style.width = `${status.cpu}%`;
    ramUsageVal.textContent = `${status.ram}%`;
    ramProgressBar.style.width = `${status.ram}%`;

    // Ollama models list dropdown syncing
    if (status.models) {
        // Update pulled models sidebar view
        pulledModelsList.innerHTML = "";
        status.models.forEach(model => {
            const div = document.createElement("div");
            div.className = "model-tag";
            if (model === status.current_model) {
                div.classList.add("active");
                div.innerHTML = `<span>${model}</span> <span class="model-active-badge">Active</span>`;
            } else {
                div.textContent = model;
            }
            pulledModelsList.appendChild(div);
        });

        // Rebuild select options in settings
        const currentSelectVal = ollamaModel.value || status.current_model;
        ollamaModel.innerHTML = "";
        status.models.forEach(model => {
            const option = document.createElement("option");
            option.value = model;
            option.textContent = model;
            if (model === currentSelectVal) {
                option.selected = true;
            }
            ollamaModel.appendChild(option);
        });
    }
}

// Logs view helper
function addLog(type, text) {
    const line = document.createElement("div");
    line.className = `log-line ${type}-log`;
    
    const timestamp = new Date().toLocaleTimeString();
    line.textContent = `[${timestamp}] ${text}`;
    
    logViewer.appendChild(line);
    logViewer.scrollTop = logViewer.scrollHeight;
}

// Camera button event listener
btnCamera.addEventListener("click", () => {
    send({ type: "capture_camera" });
});

// Close game button event listener
btnCloseGame.addEventListener("click", () => {
    stopSnakeGame();
});

// Snake Game Logic
let snakeGameInterval = null;
let snake = [];
let food = {};
let dx = 20;
let dy = 0;
let score = 0;
let gameRunning = false;
const gridScale = 20;

function launchSnakeGame() {
    gameModal.classList.add("active");
    resetSnakeGame();
    gameRunning = true;
    snakeGameInterval = setInterval(gameStep, 100);
    window.addEventListener("keydown", handleGameInput);
}

function resetSnakeGame() {
    snake = [
        { x: 180, y: 180 },
        { x: 160, y: 180 },
        { x: 140, y: 180 }
    ];
    dx = gridScale;
    dy = 0;
    score = 0;
    gameScoreVal.textContent = score;
    spawnFood();
}

function spawnFood() {
    const cols = gameCanvas.width / gridScale;
    const rows = gameCanvas.height / gridScale;
    food = {
        x: Math.floor(Math.random() * cols) * gridScale,
        y: Math.floor(Math.random() * rows) * gridScale
    };
    for (let part of snake) {
        if (part.x === food.x && part.y === food.y) {
            spawnFood();
            break;
        }
    }
}

function handleGameInput(e) {
    if (!gameRunning) return;
    if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space"].includes(e.code)) {
        e.preventDefault();
    }
    const goingUp = dy === -gridScale;
    const goingDown = dy === gridScale;
    const goingRight = dx === gridScale;
    const goingLeft = dx === -gridScale;

    if ((e.key === "ArrowLeft" || e.key.toLowerCase() === "a") && !goingRight) {
        dx = -gridScale;
        dy = 0;
    }
    if ((e.key === "ArrowUp" || e.key.toLowerCase() === "w") && !goingDown) {
        dx = 0;
        dy = -gridScale;
    }
    if ((e.key === "ArrowRight" || e.key.toLowerCase() === "d") && !goingLeft) {
        dx = gridScale;
        dy = 0;
    }
    if ((e.key === "ArrowDown" || e.key.toLowerCase() === "s") && !goingUp) {
        dx = 0;
        dy = gridScale;
    }
}

function gameStep() {
    if (hasGameEnded()) {
        clearInterval(snakeGameInterval);
        gameRunning = false;
        alert(`Game Over! Your score: ${score}`);
        return;
    }
    const head = { x: snake[0].x + dx, y: snake[0].y + dy };
    snake.unshift(head);
    if (snake[0].x === food.x && snake[0].y === food.y) {
        score += 10;
        gameScoreVal.textContent = score;
        spawnFood();
    } else {
        snake.pop();
    }
    drawGame();
}

function drawGame() {
    const ctx = gameCanvas.getContext("2d");
    ctx.fillStyle = "rgba(10, 12, 22, 0.9)";
    ctx.fillRect(0, 0, gameCanvas.width, gameCanvas.height);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.02)";
    for (let i = 0; i < gameCanvas.width; i += gridScale) {
        ctx.beginPath();
        ctx.moveTo(i, 0);
        ctx.lineTo(i, gameCanvas.height);
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(0, i);
        ctx.lineTo(gameCanvas.width, i);
        ctx.stroke();
    }
    snake.forEach((part, index) => {
        const isHead = index === 0;
        ctx.fillStyle = isHead ? "#818cf8" : "rgba(99, 102, 241, " + (1 - index/snake.length * 0.7) + ")";
        ctx.strokeStyle = "rgba(0, 0, 0, 0.3)";
        ctx.beginPath();
        if (ctx.roundRect) {
            ctx.roundRect(part.x, part.y, gridScale - 1, gridScale - 1, isHead ? 6 : 4);
        } else {
            ctx.rect(part.x, part.y, gridScale - 1, gridScale - 1);
        }
        ctx.fill();
        ctx.stroke();
    });
    ctx.fillStyle = "#ef4444";
    ctx.beginPath();
    ctx.arc(food.x + gridScale/2, food.y + gridScale/2, gridScale/2 - 2, 0, 2 * Math.PI);
    ctx.fill();
}

function hasGameEnded() {
    if (snake[0].x < 0 || snake[0].x >= gameCanvas.width || snake[0].y < 0 || snake[0].y >= gameCanvas.height) {
        return true;
    }
    for (let i = 4; i < snake.length; i++) {
        if (snake[i].x === snake[0].x && snake[i].y === snake[0].y) {
            return true;
        }
    }
    return false;
}

function stopSnakeGame() {
    clearInterval(snakeGameInterval);
    gameRunning = false;
    window.removeEventListener("keydown", handleGameInput);
    gameModal.classList.remove("active");
}

// Rive Mascot helper functions
function initMascot() {
    const canvas = document.getElementById("mascotCanvas");
    if (!canvas) return;
    
    if (typeof rive === "undefined") {
        console.warn("Rive library is not loaded. Falling back to the HUD Orb.");
        showFallbackLogo();
        return;
    }
    
    try {
        mascotRive = new rive.Rive({
            src: "tiny_mascot.riv",
            canvas: canvas,
            autoplay: true,
            stateMachines: "Main State Machine",
            onLoad: () => {
                try {
                    mascotRive.resizeDrawingSurfaceToCanvas();
                    
                    const inputs = mascotRive.stateMachineInputs("Main State Machine");
                    poseInput = inputs.find(i => i.name === "pose");
                    visemeInput = inputs.find(i => i.name === "mouthVisemeCode");
                    
                    console.log("Rive Mascot loaded successfully.");
                    updateMascotState(appState);
                } catch (err) {
                    console.error("Error configuring Rive inputs:", err);
                    showFallbackLogo();
                }
            },
            onLoadError: (err) => {
                console.error("Failed to load Rive mascot file:", err);
                showFallbackLogo();
            }
        });
        
        // Canvas click behaves exactly like the HUD Orb
        canvas.addEventListener("click", toggleListening);
    } catch (e) {
        console.error("Rive initialization failed:", e);
        showFallbackLogo();
    }
}

function showFallbackLogo() {
    const canvas = document.getElementById("mascotCanvas");
    const orbOuter = document.getElementById("orbOuter");
    if (canvas) canvas.style.display = "none";
    if (orbOuter) orbOuter.style.display = "flex";
}

function updateMascotState(state) {
    if (!poseInput) return;
    
    stopLipsync();
    
    if (state === "idle") {
        poseInput.value = "idle";
        if (visemeInput) visemeInput.value = "sil";
    } else if (state === "listening") {
        poseInput.value = "recording";
        if (visemeInput) visemeInput.value = "sil";
    } else if (state === "thinking") {
        poseInput.value = "thinking";
        if (visemeInput) visemeInput.value = "sil";
    } else if (state === "speaking") {
        poseInput.value = "idle";
        startLipsync();
    }
}

function startLipsync() {
    stopLipsync();
    lipsyncInterval = setInterval(() => {
        if (visemeInput) {
            const idx = Math.floor(Math.random() * visemeCodes.length);
            visemeInput.value = visemeCodes[idx];
        }
    }, 150);
}

function stopLipsync() {
    if (lipsyncInterval) {
        clearInterval(lipsyncInterval);
        lipsyncInterval = null;
    }
    if (visemeInput) {
        visemeInput.value = "sil";
    }
}

// Start connection and Mascot
initMascot();
connect();
