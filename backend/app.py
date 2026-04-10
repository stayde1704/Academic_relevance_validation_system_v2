from flask import Flask
from flask_cors import CORS
from routes.evaluate import evaluate_bp
from routes.feedback import feedback_bp

app = Flask(__name__)
CORS(app)

# Register blueprints
app.register_blueprint(evaluate_bp)
app.register_blueprint(feedback_bp)

@app.route("/health")
def health():
    return {"status": "ok"}, 200

if __name__ == "__main__":
    app.run(debug=True, port=5000, use_reloader=False)