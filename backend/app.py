from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
import os

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "db.sqlite3")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + DB_PATH
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

#Broad Class to track player progress
class PlayerProgress(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bosses_defeated_count = db.Column(db.Integer, default=0)
    runes_collected = db.Column(db.Integer, default=0)

    def to_dict(self):
        return {
            "id": self.id,
            "bosses_defeated_count": self.bosses_defeated_count,
            "runes_collected": self.runes_collected,
        }

with app.app_context():
    if not os.path.exists(DB_PATH):
        db.create_all()
    if PlayerProgress.query.first() is None:
        save = PlayerProgress(bosses_defeated_count=0, runes_collected=0)
        db.session.add(save)
        db.session.commit()


# Endpoint to get current player state ("GET")
@app.route("/api/state", methods=["GET"])
def get_state():
    save = PlayerProgress.query.first()
    if save is None:
        return jsonify({"error": "no save"}), 404
    return jsonify(save.to_dict()), 200

# Endpoint to update player state ("POST")
@app.route("/api/state", methods=["POST"])
def post_state():
    data = request.get_json() or {}
    save = PlayerProgress.query.first()
    if save is None:
        save = PlayerProgress()
        db.session.add(save)

    if "bosses_defeated_count" in data:
        save.bosses_defeated_count = int(data["bosses_defeated_count"])
    if "runes_collected" in data:
        save.runes_collected = int(data["runes_collected"])

    db.session.commit()
    return jsonify({"status": "ok", "data": save.to_dict()}), 200

# Simple index route to display current save state
@app.route("/")
def index():
    s = PlayerProgress.query.first()
    return f"<h3>Save</h3><pre>{s.to_dict() if s else 'no save'}</pre>"

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
