# app.py
import random, string
from flask import Flask, render_template, request, redirect, url_for, session
from flask_socketio import SocketIO, emit, join_room
from collections import Counter
import os

IS_PROD = os.environ.get("PORT") is not None


app = Flask(__name__)
app.secret_key = "supersecretkey"
socketio = SocketIO(app, cors_allowed_origins="*")

# In-memory game store
games = {}

# Hardcoded questions (expand later or move to DB)
QUESTIONS = [
    "What’s the worst thing to hear right before surgery?",
    "Invent a new holiday.",
    "What’s the most awkward thing to shout in a crowded room?",
    "If you could replace your nose with anything, what would it be?",
    "Worst advice to give on a first date?"
]

def generate_code(length=4):
    return ''.join(random.choices(string.ascii_uppercase, k=length))

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/create", methods=["GET", "POST"])
def create():
    if request.method == "POST":
        name = request.form["name"]
        rounds = int(request.form["rounds"])
        code = generate_code()

        games[code] = {
            "leader": name,
            "rounds": rounds,
            "current_round": 0,
            "players": {},          # {name: {score: 0}}
            "state": "lobby",
            "current_question": None,
            "answers": {},          # {player: answer}
            "votes": {}             # {player: voted_answer}
        }

        session["player_name"] = name
        session["game_code"] = code
        return redirect(url_for("lobby", code=code))

    return render_template("create.html")

@app.route("/join", methods=["GET", "POST"])
def join():
    if request.method == "POST":
        name = request.form["name"]
        code = request.form["code"].upper()

        if code in games:
            if name in games[code]["players"]:
                return "Name already taken", 400
            games[code]["players"][name] = {"score": 0}
            session["player_name"] = name
            session["game_code"] = code
            return redirect(url_for("lobby", code=code))
        return "Game not found", 404
    return render_template("join.html")

@app.route("/lobby/<code>")
def lobby(code):
    return render_template("lobby.html", code=code, game=games[code])

@app.route("/play/<code>")
def play(code):
    return render_template("play.html", code=code)

@app.route("/vote/<code>")
def vote(code):
    return render_template("vote.html", code=code)

@app.route("/results/<code>")
def results(code):
    return render_template("results.html", code=code)

# -------------------
# SocketIO Handlers
# -------------------

@socketio.on("join_game")
def handle_join(data):
    code = data["code"]
    name = data["name"]
    join_room(code)
    emit("player_joined", {"name": name}, room=code)

@socketio.on("start_game")
def handle_start(data):
    code = data["code"]
    game = games[code]
    game["state"] = "playing"
    game["current_round"] = 1
    send_question(code)
    emit("game_started", room=code)

def send_question(code):
    game = games[code]
    question = random.choice(QUESTIONS)
    game["current_question"] = question
    game["answers"].clear()
    game["votes"].clear()
    emit("new_question", {"question": question}, room=code)

@socketio.on("submit_answer")
def handle_answer(data):
    code = data["code"]
    name = data["name"]
    answer = data["answer"]

    game = games[code]
    game["answers"][name] = answer

    # If all players have answered, move to voting
    if len(game["answers"]) == len(game["players"]):
        answers = list(game["answers"].values())
        emit("show_answers", {"answers": answers}, room=code)
        emit("voting_phase", room=code)

@socketio.on("submit_vote")
def handle_vote(data):
    code = data["code"]
    name = data["name"]
    vote = data["vote"]

    game = games[code]
    game["votes"][name] = vote

    # Once all votes are in, tally
    if len(game["votes"]) == len(game["players"]):
        tally_votes(code)

def tally_votes(code):
    game = games[code]
    vote_counts = Counter(game["votes"].values())

    # Find winner(s)
    if vote_counts:
        winner_answer, _ = vote_counts.most_common(1)[0]
        # Give point to the player who wrote that answer
        for player, ans in game["answers"].items():
            if ans == winner_answer:
                game["players"][player]["score"] += 1
                break

    emit("update_scores", {"players": game["players"]}, room=code)
    emit("round_results", room=code)

    # Check if more rounds left
    if game["current_round"] < game["rounds"]:
        game["current_round"] += 1
        send_question(code)
        emit("next_round", room=code)
    else:
        game["state"] = "finished"
        emit("game_over", room=code)

# -------------------
# Run
# -------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))  # Render injects PORT, default 5000 locally
    host = "0.0.0.0" if IS_PROD else "127.0.0.1"
    socketio.run(app, host=host, port=port, debug=not IS_PROD)
