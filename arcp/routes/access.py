"""Revocable member access, separate from the administrator login."""
import hashlib
import secrets
from datetime import datetime, timedelta

from flask import (
    Blueprint, abort, flash, g, redirect, render_template, request, session, url_for,
)
from flask_login import current_user

from arcp.extensions import db
from arcp.models import Member, MemberGrant, Paper

access_bp = Blueprint('access', __name__)
LINK_DAYS = 30


def active_member(digest):
    return (Member.query.join(MemberGrant)
            .filter(MemberGrant.digest == digest, MemberGrant.expires_at > datetime.utcnow(),
                    Member.archived.is_(False)).first())


@access_bp.before_app_request
def load_identity():
    if request.endpoint == 'static':
        return
    g.is_admin = current_user.is_authenticated and current_user.is_admin
    g.member = None
    if not g.is_admin and 'grant' in session:
        g.member = active_member(session['grant'])
        if not g.member:
            session.pop('grant')
            flash('专属链接已失效，请联系管理员重新生成。', 'warning')


@access_bp.after_app_request
def protect_pages(response):
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    if request.endpoint != 'static':
        response.headers['Cache-Control'] = 'private, no-store'
    return response


def revoke_member(member_id):
    MemberGrant.query.filter_by(member_id=member_id).delete()


@access_bp.post('/admin/member/<int:member_id>/link')
def issue(member_id):
    if not g.is_admin:
        abort(403)
    member = Member.query.filter_by(id=member_id, archived=False).first_or_404()
    grant = db.session.get(MemberGrant, member.id)
    if not grant:
        grant = MemberGrant(member_id=member.id)
        db.session.add(grant)
    token = secrets.token_urlsafe(32)
    grant.digest = hashlib.sha256(token.encode()).hexdigest()
    grant.expires_at = datetime.utcnow() + timedelta(days=LINK_DAYS)
    db.session.commit()
    return render_template('access.html', token=token, member=member, days=LINK_DAYS)


@access_bp.post('/admin/member/<int:member_id>/revoke')
def revoke(member_id):
    if not g.is_admin:
        abort(403)
    revoke_member(member_id)
    db.session.commit()
    flash('链接已撤销，原会话也已失效。', 'success')
    return redirect(url_for('admin.admin_dashboard', _anchor='members'))


@access_bp.route('/join', methods=['GET', 'POST'])
def join():
    # 浏览器用 URL fragment 接收密钥，清空地址后经受 CSRF 保护的表单提交。
    if request.method == 'GET':
        return render_template('access.html')
    token = request.form.get('token', '')
    digest = hashlib.sha256(token.encode()).hexdigest()
    if len(token) != 43 or not active_member(digest):
        return render_template('access.html', invalid=True), 403
    session.clear()
    session['grant'] = digest
    return redirect(url_for('access.personal'))


@access_bp.get('/me')
def personal():
    if not g.member:
        return redirect(url_for('main.index'))
    papers = Paper.query.filter_by(owner_id=g.member.id).order_by(Paper.date.desc(), Paper.id).all()
    return render_template('personal.html', papers=papers)


@access_bp.post('/leave')
def leave():
    session.clear()
    return redirect(url_for('main.index'))
