"""MedSecure Flask 应用包（create_app 应用工厂）。"""

from flask import Flask


def create_app():
    app = Flask(__name__)
    app.config.from_object('app.config.Config')

    from app import db
    db.init_app(app)

    from app import db_q04
    db_q04.init_app(app)

    from app.auth import load_current_user
    app.before_request(load_current_user)

    from app.routes.admin import admin_bp
    from app.routes.admin_challenge import admin_challenge_bp
    from app.routes.auth import auth_bp
    from app.routes.challenge import challenge_bp
    from app.routes.doctor import doctor_bp
    from app.routes.lab import lab_bp
    from app.routes.legacy import legacy_bp
    from app.routes.main import main_bp
    from app.routes.patient import patient_bp
    from app.routes.recovery import recovery_bp
    from app.routes.search import search_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(patient_bp)
    app.register_blueprint(doctor_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(admin_challenge_bp)
    app.register_blueprint(challenge_bp)
    app.register_blueprint(legacy_bp)
    app.register_blueprint(recovery_bp)
    app.register_blueprint(search_bp)
    app.register_blueprint(lab_bp)

    from app.routes import alerts, traffic
    traffic.init_app(app)
    alerts.init_app(app)

    @app.errorhandler(500)
    def internal_error(exc):
        return '服务器内部错误', 500

    @app.errorhandler(404)
    def not_found(exc):
        return '页面不存在', 404

    return app
