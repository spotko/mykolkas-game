import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import socketio
import random
import asyncio
import os # НОВЕ: Для роботи з хмарними портами

sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins='*')
app = FastAPI()
socket_app = socketio.ASGIApp(sio, app)

players = {}
scores = {} 
current_round_cards = [] 

game_state = 'playing' 
battling_players = []  
must_draw_first = None 
game_started = False 

is_processing_round = False 
max_score_limit = 3 

turn_queue = []
current_turn_player = None

hidden_deck = [] 
board = []       

suits_info = {
    'Піка': {'symbol': '♠', 'color': 'black'},
    'Хреста': {'symbol': '♣', 'color': 'black'},
    'Черва': {'symbol': '♥', 'color': '#d32f2f'},
    'Бубна': {'symbol': '♦', 'color': '#d32f2f'}
}
ranks = ['6', '7', '8', '9', '10', 'В', 'Д', 'К', 'Т'] 
card_values = {'6': 6, '7': 7, '8': 8, '9': 9, '10': 10, 'В': 11, 'Д': 12, 'К': 13, 'Т': 14}

def reset_table():
    global hidden_deck, board, current_round_cards
    deck = [{'rank': r, 'suit': s, 'value': card_values[r], 'symbol': suits_info[s]['symbol'], 'color': suits_info[s]['color']} for s in suits_info for r in ranks]
    random.shuffle(deck)
    hidden_deck = deck
    board = [None] * 36 
    current_round_cards = []

def get_mykolka_starter():
    names = list(players.values())
    if not names: return None
    for n in names:
        if "Миколка" in n: return n
    for n in names:
        if "Микола" in n: return n
    return names[0] 

def build_turn_queue(starter, active_list):
    if not active_list: return []
    if starter not in active_list:
        starter = active_list[0]
    idx = active_list.index(starter)
    return active_list[idx:] + active_list[:idx]

reset_table()

@app.get("/")
async def get_game_table():
    html_content = """
    <html>
        <head>
            <title>Миколкина Гра</title>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <script src="https://cdn.socket.io/4.7.2/socket.io.min.js"></script>
            <style>
                body { background-color: #1e5c3a; color: white; text-align: center; font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 0; padding: 20px; }
                .btn { padding: 10px 20px; font-size: 16px; cursor: pointer; border-radius: 8px; border: none; font-weight: bold; margin: 5px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); transition: 0.2s; }
                .btn:active { transform: translateY(2px); }
                .btn-draw { background-color: white; color: black; }
                #game-screen { display: none; }
                #scoreboard { background-color: rgba(0,0,0,0.4); padding: 10px 20px; border-radius: 12px; display: inline-block; margin-bottom: 15px; }
                
                #table-container { display: flex; flex-wrap: wrap; justify-content: center; gap: 10px; max-width: 800px; margin: 20px auto; }
                .card { width: 60px; height: 90px; border-radius: 8px; box-shadow: 2px 2px 5px rgba(0,0,0,0.4); position: relative; display: flex; flex-direction: column; justify-content: center; align-items: center; font-weight: bold; user-select: none; }
                
                .face-down { 
                    background: repeating-linear-gradient(45deg, #0d3b22, #0d3b22 5px, #145230 5px, #145230 10px); 
                    border: 2px solid #fff; 
                    cursor: pointer; 
                }
                .face-down:hover { transform: translateY(-5px); }
                
                .face-up { background-color: white; border: 1px solid #ccc; cursor: default; }
                .card-rank { font-size: 20px; position: absolute; top: 5px; left: 5px; line-height: 1; }
                .card-symbol { font-size: 35px; }
                .card-player { font-size: 10px; background: rgba(0,0,0,0.8); color: white; padding: 2px 5px; border-radius: 10px; position: absolute; bottom: 5px; width: 80%; box-sizing: border-box; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
                
                #turn-indicator { background-color: #ffeb3b; color: black; padding: 10px 20px; border-radius: 10px; display: inline-block; font-size: 20px; font-weight: bold; margin-bottom: 15px; box-shadow: 0 4px 8px rgba(0,0,0,0.3); }
            </style>
        </head>
        <body>
            <h1>🃏 Миколкина Гра <span style="font-size: 14px; color: #a5d6a7; vertical-align: middle;">v1.0</span></h1>
            
            <div id="login-screen">
                <div style="margin-bottom: 25px;">
                    <h2>Введи своє ім'я:</h2>
                    <input type="text" id="player-name" style="padding: 10px; font-size: 18px; border-radius: 8px; border: none; outline: none;">
                </div>
                
                <div id="settings-div" style="background: rgba(0,0,0,0.2); padding: 15px; border-radius: 10px; display: inline-block; margin-bottom: 25px;">
                    <h3 style="margin-top: 0;">Налаштування гри:</h3>
                    Граємо до <input type="number" id="max-score" value="3" min="1" max="10" style="width: 50px; padding: 5px; font-size: 16px; border-radius: 5px; text-align: center;"> штрафних балів
                </div>
                <br>
                <button class="btn btn-draw" onclick="joinGame()" style="font-size: 20px; padding: 15px 30px;">Сісти за стіл</button>
            </div>

            <div id="game-screen">
                <div id="scoreboard">
                    <h3 style="margin: 0 0 5px 0;">Рахунок (до <span id="limit-display">3</span> балів):</h3>
                    <div id="scores-text" style="font-size: 18px; font-weight: bold; color: #ffd700;">Поки що по нулях</div>
                </div>
                <br>
                
                <div id="turn-indicator" style="display: none;"></div>
                
                <h3 id="status-text" style="color: #a5d6a7; margin-bottom: 5px;">Чекаємо гравців...</h3>
                
                <div id="table-container"></div>
            </div>

            <script>
                const socket = io();
                let myPlayerName = ""; 
                
                socket.on('init_settings', function(data) {
                    if (!data.is_first) {
                        const settingsDiv = document.getElementById('settings-div');
                        settingsDiv.innerHTML = `
                            <h3 style="margin-top: 0;">Налаштування гри:</h3>
                            Граємо до <b>${data.current_limit}</b> штрафних балів
                            <div style="font-size: 12px; margin-top: 5px; color: #a5d6a7;">(ліміт встановлено творцем кімнати)</div>
                        `;
                    }
                });
                
                function joinGame() {
                    const nameInput = document.getElementById('player-name').value;
                    const maxScoreInput = document.getElementById('max-score') ? document.getElementById('max-score').value : null;
                    
                    if (nameInput.trim() !== "") {
                        socket.emit('player_join', { name: nameInput, max_score: maxScoreInput });
                    }
                }

                socket.on('join_rejected', function(data) {
                    alert(data.message);
                });

                socket.on('join_accepted', function(data) {
                    myPlayerName = data.name; 
                    document.getElementById('login-screen').style.display = 'none';
                    document.getElementById('game-screen').style.display = 'block';
                });

                function drawCard(index) { socket.emit('draw_card', { card_index: index }); }

                socket.on('update_scores', function(data) {
                    let scoreHtml = "";
                    const scoresObj = data.scores;
                    const keys = Object.keys(scoresObj);
                    
                    if (keys.length === 0) {
                        scoreHtml = "Поки що по нулях";
                    } else {
                        let parts = [];
                        for (const pName of keys) {
                            let s = scoresObj[pName];
                            if (pName === myPlayerName) {
                                parts.push(`<span style="color: #a5d6a7; text-decoration: underline;">${pName}: ${s}</span>`);
                            } else {
                                parts.push(`${pName}: ${s}`);
                            }
                        }
                        scoreHtml = parts.join(" | ");
                    }
                    
                    document.getElementById('scores-text').innerHTML = scoreHtml;
                    document.getElementById('limit-display').innerText = data.limit;
                });

                socket.on('status_update', function(data) {
                    document.getElementById('status-text').innerText = data.message;
                });
                
                socket.on('turn_update', function(data) {
                    const turnDiv = document.getElementById('turn-indicator');
                    if (data.current_player) {
                        turnDiv.style.display = 'inline-block';
                        turnDiv.innerHTML = "👉 Зараз хід: <b>" + data.current_player + "</b>";
                    } else {
                        turnDiv.style.display = 'none';
                    }
                });

                socket.on('error_msg', function(data) {
                    alert(data.message);
                });

                socket.on('round_result', function(data) {
                    alert(data.message); 
                });

                socket.on('board_update', function(data) {
                    const container = document.getElementById('table-container');
                    container.innerHTML = ''; 
                    
                    data.board.forEach((slot, index) => {
                        const cardDiv = document.createElement('div');
                        cardDiv.className = 'card';
                        
                        if (slot === null) {
                            cardDiv.classList.add('face-down');
                            cardDiv.onclick = () => drawCard(index);
                        } else if (slot === 'discarded') {
                            cardDiv.style.visibility = 'hidden';
                        } else {
                            cardDiv.classList.add('face-up');
                            cardDiv.style.color = slot.card.color;
                            cardDiv.innerHTML = `
                                <div class="card-rank">${slot.card.rank}</div>
                                <div class="card-symbol">${slot.card.symbol}</div>
                                <div class="card-player">${slot.player}</div>
                            `;
                        }
                        container.appendChild(cardDiv);
                    });
                });
            </script>
        </body>
    </html>
    """
    return HTMLResponse(content=html_content)

@sio.on('connect')
async def handle_connect(sid, environ):
    await sio.emit('init_settings', {'is_first': len(players) == 0, 'current_limit': max_score_limit}, to=sid)

async def broadcast_turn():
    await sio.emit('turn_update', {'current_player': current_turn_player})

@sio.on('player_join')
async def handle_join(sid, data):
    global must_draw_first, game_started, max_score_limit, turn_queue, current_turn_player
    
    if game_started:
        await sio.emit('join_rejected', {'message': '🛑 На жаль, гра вже почалася! Долучитися до цієї партії неможливо.'}, to=sid)
        return
        
    player_name = data['name'].strip()
    
    if "миколка" in player_name.lower() and "👑" not in player_name:
        player_name += " 👑"
        
    await sio.emit('join_accepted', {'name': player_name}, to=sid)
    
    if len(players) == 0 and data.get('max_score') is not None:
        max_score_limit = int(data['max_score'])
        
    players[sid] = player_name
    
    if player_name not in scores:
        scores[player_name] = 0
        
    await update_scores_display()
    await sio.emit('board_update', {'board': board}, to=sid)
    
    must_draw_first = get_mykolka_starter()
    turn_queue = build_turn_queue(must_draw_first, list(players.values()))
    current_turn_player = turn_queue[0] if turn_queue else None
    
    await sio.emit('status_update', {'message': 'Очікуємо хід гравців...'})
    await broadcast_turn()

@sio.on('disconnect')
async def handle_disconnect(sid):
    global must_draw_first, game_started, turn_queue, current_turn_player
    if sid in players:
        name = players[sid]
        del players[sid]
        
        if name in turn_queue:
            turn_queue.remove(name)
            
        if not game_started:
            must_draw_first = get_mykolka_starter()
            turn_queue = build_turn_queue(must_draw_first, list(players.values()))
            current_turn_player = turn_queue[0] if turn_queue else None
            await sio.emit('status_update', {'message': 'Очікуємо хід гравців...'})
            await broadcast_turn()
        else:
            if current_turn_player == name:
                current_turn_player = turn_queue[0] if turn_queue else None
                await broadcast_turn()
            await check_auto_end()

@sio.on('draw_card')
async def handle_draw(sid, data):
    global board, current_round_cards, game_state, battling_players, must_draw_first, game_started, is_processing_round, turn_queue, current_turn_player
    
    if is_processing_round:
        await sio.emit('error_msg', {'message': '⏳ Зачекай! Підбиваємо підсумки...'}, to=sid)
        return

    player_name = players.get(sid, "Невідомий")
    card_index = data['card_index']
    
    if board[card_index] is not None:
        return 
        
    if player_name != current_turn_player:
        await sio.emit('error_msg', {'message': f'🛑 Зараз не твій хід! Має ходити: {current_turn_player}'}, to=sid)
        return
    
    game_started = True 
    
    drawn_card = hidden_deck[card_index]
    board[card_index] = {'player': player_name, 'card': drawn_card}
    current_round_cards.append({'player': player_name, 'card': drawn_card})
    
    await sio.emit('board_update', {'board': board})
    
    if turn_queue:
        turn_queue.pop(0) 
        
    if turn_queue:
        current_turn_player = turn_queue[0]
        await broadcast_turn()
    else:
        current_turn_player = None
        await broadcast_turn()
    
    await check_auto_end()

async def check_auto_end():
    global is_processing_round
    if is_processing_round:
        return
        
    expected_players = len(battling_players) if game_state == 'battle' else len(players)
    
    if expected_players > 1 and len(current_round_cards) >= expected_players:
        is_processing_round = True
        asyncio.create_task(auto_end_round_task())

async def auto_end_round_task():
    global current_round_cards, game_state, battling_players, scores, must_draw_first, game_started, board, is_processing_round, turn_queue, current_turn_player
    
    await sio.emit('status_update', {'message': '⏳ Всі витягнули карти! Визначаємо результат...'})
    await asyncio.sleep(2.5)
    
    if not current_round_cards:
        is_processing_round = False
        return 
        
    min_value = min(item['card']['value'] for item in current_round_cards)
    losers = [item for item in current_round_cards if item['card']['value'] == min_value]
    
    for i in range(len(board)):
        if isinstance(board[i], dict):
            board[i] = 'discarded'
    
    if len(losers) == 1:
        loser_name = losers[0]['player']
        loser_card = losers[0]['card']
        scores[loser_name] += 1
        must_draw_first = loser_name
        
        msg = f"🚨 {loser_name} витягнув найменшу ({loser_card['rank']} {loser_card['symbol']}) і отримує 1 бал!"
        
        if scores[loser_name] >= max_score_limit:
            msg += f"\n\n💀 ГРА ЗАВЕРШЕНА! {loser_name} програв!"
            for p in scores: scores[p] = 0
            game_started = False
            must_draw_first = get_mykolka_starter()
            await sio.emit('status_update', {'message': '🔄 Початок нової гри!'})
            reset_table() 
        else:
            await sio.emit('status_update', {'message': 'Очікуємо хід гравців...'})
            if board.count(None) < len(players):
                reset_table()
                msg += "\n🔄 На столі мало карт. Розкладаємо нову колоду!"
                
        game_state = 'playing'
        battling_players = []
        
        turn_queue = build_turn_queue(must_draw_first, list(players.values()))
        current_turn_player = turn_queue[0] if turn_queue else None
        
    else:
        battling_players = [item['player'] for item in losers]
        
        original_order = list(players.values())
        battling_players.sort(key=lambda x: original_order.index(x))
        
        msg = f"⚔️ БАТЛ! Однакові найменші карти у: {', '.join(battling_players)}.\nВони тягнуть ще раз з карт на столі!"
        game_state = 'battle'
        await sio.emit('status_update', {'message': f'🔥 ЙДЕ БАТЛ МІЖ: {", ".join(battling_players)}'})
        
        if board.count(None) < len(battling_players):
            reset_table()
            msg += "\n🔄 На столі не вистачає карт для батлу. Розкладаємо нову колоду!"
            
        turn_queue = battling_players.copy()
        current_turn_player = turn_queue[0]
            
    current_round_cards = []
    
    await sio.emit('round_result', {'message': msg})
    await update_scores_display()
    await sio.emit('board_update', {'board': board})
    await broadcast_turn()
    
    is_processing_round = False

async def update_scores_display():
    await sio.emit('update_scores', {'scores': scores, 'limit': max_score_limit})

# НОВЕ: Змінено хост і порт для роботи в хмарному середовищі
if __name__ == "__main__":
    # Render (і схожі сервіси) самі кажуть, на якому порту запускатись через змінну PORT
    port = int(os.environ.get("PORT", 8000))
    # host="0.0.0.0" означає, що сервер відкритий для підключень з інтернету
    uvicorn.run(socket_app, host="0.0.0.0", port=port)