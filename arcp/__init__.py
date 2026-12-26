import gzip
import sys
from flask import Flask, request
from flask_wtf.csrf import CSRFError, CSRFProtect
from arcp.config import Config
from arcp.extensions import db, mail, login_manager
from arcp.models import User
from arcp.routes import main_bp, admin_bp
from arcp.routes.access import access_bp
from arcp.routes.publications import publications_bp
from arcp.cli import register_cli_commands
from arcp.scheduler import init_scheduler
from arcp.bootstrap import ensure_database
from arcp.services import auto_update_grades

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # 初始化扩展
    CSRFProtect(app)
    db.init_app(app)
    mail.init_app(app)
    login_manager.init_app(app)

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return '表单验证失败，请刷新原页面后重试。', 400

    # 注册蓝图
    app.register_blueprint(access_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(publications_bp)

    # 注册 CLI 命令
    register_cli_commands(app)

    # 用户加载器
    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # 模板全局变量：当前年份（用于页脚等）
    @app.context_processor
    def inject_globals():
        from datetime import datetime
        return {'current_year_global': datetime.now().year}

    @app.before_request
    def update_member_grades_if_needed():
        if request.endpoint != 'static':
            auto_update_grades()

    @app.after_request
    def optimize_static_files(response):
        # 只缓存、压缩随程序发布的静态资源。页面、专属链接和用户文件保持私有。
        if request.endpoint != 'static' or response.status_code not in (200, 304):
            return response
        if not app.debug:
            response.cache_control.no_cache = None
            response.cache_control.public = True
            response.cache_control.max_age = 300
        if response.mimetype not in ('text/css', 'text/javascript', 'application/javascript', 'image/svg+xml'):
            return response
        response.vary.add('Accept-Encoding')
        etag, _ = response.get_etag()
        if etag:
            response.set_etag(etag, weak=True)
        if (response.status_code == 200 and (response.content_length or 0) >= 1024
                and 'Content-Encoding' not in response.headers
                and request.accept_encodings.best_match(['gzip', 'identity']) == 'gzip'):
            response.direct_passthrough = False
            response.set_data(gzip.compress(response.get_data(), compresslevel=5, mtime=0))
            response.headers['Content-Encoding'] = 'gzip'
            response.headers.pop('Accept-Ranges', None)
        return response

    # 避免在执行 CLI（如 db-init）时启动后台定时任务
    is_cli = len(sys.argv) > 1 and sys.argv[1] in ['db-init', 'change-password']

    if not is_cli:
        # 自动补齐新增表并迁移历史数据（成员、开会日配置）
        ensure_database(app)
        with app.app_context():
            init_scheduler(app)

    return app
