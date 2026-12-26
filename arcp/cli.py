import secrets
import click
from flask import current_app
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash
from getpass import getpass
from arcp.bootstrap import ensure_database
from arcp.extensions import db
from arcp.models import User, EmailConfig

@click.command('db-init')
@with_appcontext
def db_init():
    """初始化表结构和管理员，让管理员自行录入成员和排期。"""
    ensure_database(current_app)
    if not EmailConfig.query.first():
        db.session.add(EmailConfig())
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', is_admin=True)
        admin.set_password(secrets.token_urlsafe(32))
        db.session.add(admin)
    db.session.commit()
    click.echo('数据库初始化完成。首次使用请执行 flask change-password 设置管理员密码。')


@click.command('change-password')
@with_appcontext
def change_password():
    """交互式修改管理员密码"""
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        print('错误: 未找到管理员账户！')
        return
    
    print('正在更改管理员密码...')
    new_password = getpass('请输入新密码: ')
    if len(new_password) < 8:
        print('错误: 密码长度必须至少为8个字符')
        return
        
    confirm_password = getpass('请再次输入新密码: ')
    
    if new_password == confirm_password:
        admin.password_hash = generate_password_hash(new_password)
        db.session.commit()
        print('密码已成功更新！')
    else:
        print('错误: 两次输入的密码不一致')

def register_cli_commands(app):
    app.cli.add_command(db_init)
    app.cli.add_command(change_password)
