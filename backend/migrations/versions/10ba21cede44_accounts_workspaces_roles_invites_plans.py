"""accounts, sessions, workspace roles, invites, plans (AgentAxis P1/P2)

Adds real logins and workspaces:
  * accounts, auth_sessions: email + password logins (scrypt hashes) and sessions (token hashes)
  * roles, member_roles: Discord-style roles with permissions, per workspace
  * invites: unique keys (hashed) that let people join a workspace
  * subscriptions, licences, usage_counters: plans, licence codes, monthly usage
  * users becomes "workspace member": + account_id, is_owner, status; - demo_key, role

Existing data (for databases from the WorkforceOS demo): every organization
gets the default roles and a Free subscription; its first "manager" becomes
the owner, other managers get the Manager role, employees get Member. The
demo login keys are dropped (those members have no account until they
claim one). Downgrade restores demo_key/role columns with placeholder values.

Revision ID: 10ba21cede44
Revises: 9bad84e2455e
Create Date: 2026-12-13 12:48:15.879899

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# A frozen copy of the default roles at the time of this migration (app code may change later).
_ALL = ["audit.view", "billing.manage", "data.view", "evaluations.manage", "leave.manage", "members.invite",
        "members.manage", "memory.manage", "projects.manage", "roles.manage", "tasks.review", "workspace.manage"]
DEFAULT_ROLES = [
    {"name": "Admin", "color": "#b91c1c", "permissions": [p for p in _ALL if p != "billing.manage"],
     "is_default": False},
    {"name": "Manager", "color": "#1d4ed8", "permissions": [
        "audit.view", "data.view", "evaluations.manage", "leave.manage", "members.invite", "memory.manage",
        "projects.manage", "tasks.review"], "is_default": False},
    {"name": "Member", "color": "#475569", "permissions": [], "is_default": True},
]


# revision identifiers, used by Alembic.
revision: str = '10ba21cede44'
down_revision: Union[str, Sequence[str], None] = '9bad84e2455e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('accounts',
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('display_name', sa.String(length=100), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('1'), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('accounts', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_accounts_email'), ['email'], unique=True)

    op.create_table('auth_sessions',
    sa.Column('account_id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('active_org_id', sa.Integer(), nullable=True),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('user_agent', sa.String(length=200), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ),
    sa.ForeignKeyConstraint(['active_org_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('auth_sessions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_auth_sessions_account_id'), ['account_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_auth_sessions_token_hash'), ['token_hash'], unique=True)

    op.create_table('licences',
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('code_hint', sa.String(length=4), nullable=False),
    sa.Column('plan', sa.String(length=20), nullable=False),
    sa.Column('months', sa.Integer(), nullable=False),
    sa.Column('note', sa.String(length=120), nullable=False),
    sa.Column('redeemed_org_id', sa.Integer(), nullable=True),
    sa.Column('redeemed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['redeemed_org_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('licences', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_licences_code_hash'), ['code_hash'], unique=True)

    op.create_table('roles',
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('color', sa.String(length=7), nullable=False),
    sa.Column('permissions', sa.JSON(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('is_default', sa.Boolean(), server_default=sa.text('0'), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('roles', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_roles_org_id'), ['org_id'], unique=False)
        batch_op.create_index('uq_roles_org_name', ['org_id', 'name'], unique=True)

    op.create_table('subscriptions',
    sa.Column('plan', sa.String(length=20), nullable=False),
    sa.Column('period_end', sa.DateTime(timezone=True), nullable=True),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('subscriptions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_subscriptions_org_id'), ['org_id'], unique=False)
        batch_op.create_index('uq_subscriptions_org', ['org_id'], unique=True)

    op.create_table('usage_counters',
    sa.Column('metric', sa.String(length=40), nullable=False),
    sa.Column('period', sa.String(length=7), nullable=False),
    sa.Column('count', sa.Integer(), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('usage_counters', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_usage_counters_org_id'), ['org_id'], unique=False)
        batch_op.create_index('uq_usage_org_metric_period', ['org_id', 'metric', 'period'], unique=True)

    op.create_table('invites',
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('code_hint', sa.String(length=4), nullable=False),
    sa.Column('created_by_user_id', sa.Integer(), nullable=False),
    sa.Column('note', sa.String(length=120), nullable=False),
    sa.Column('role_ids', sa.JSON(), nullable=False),
    sa.Column('employee_id', sa.Integer(), nullable=True),
    sa.Column('title', sa.String(length=100), nullable=True),
    sa.Column('department_id', sa.Integer(), nullable=True),
    sa.Column('max_uses', sa.Integer(), nullable=False),
    sa.Column('uses', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ),
    sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('invites', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_invites_code_hash'), ['code_hash'], unique=True)
        batch_op.create_index(batch_op.f('ix_invites_org_id'), ['org_id'], unique=False)

    op.create_table('member_roles',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.Column('org_id', sa.Integer(), nullable=False),
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['org_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('member_roles', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_member_roles_org_id'), ['org_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_member_roles_role_id'), ['role_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_member_roles_user_id'), ['user_id'], unique=False)
        batch_op.create_index('uq_member_roles_user_role', ['user_id', 'role_id'], unique=True)

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('account_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('is_owner', sa.Boolean(), server_default=sa.text('0'), nullable=False))
        batch_op.add_column(sa.Column('status', sa.String(length=20), server_default='active', nullable=False))
        batch_op.create_index(batch_op.f('ix_users_account_id'), ['account_id'], unique=False)
        batch_op.create_index('uq_users_org_account', ['org_id', 'account_id'], unique=True)
        batch_op.create_foreign_key('fk_users_account_id_accounts', 'accounts', ['account_id'], ['id'])

    _migrate_existing_members()

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_demo_key'))
        batch_op.drop_column('demo_key')
        batch_op.drop_column('role')



def _migrate_existing_members() -> None:
    conn = op.get_bind()
    now = sa.func.current_timestamp()
    roles_t = sa.table('roles', sa.column('id', sa.Integer), sa.column('org_id', sa.Integer),
                       sa.column('name', sa.String), sa.column('color', sa.String), sa.column('permissions', sa.JSON),
                       sa.column('position', sa.Integer), sa.column('is_default', sa.Boolean),
                       sa.column('created_at', sa.DateTime))
    for (org_id,) in conn.execute(sa.text("SELECT id FROM organizations ORDER BY id")).all():
        role_ids = {}
        for position, spec in enumerate(DEFAULT_ROLES):
            conn.execute(roles_t.insert().values(org_id=org_id, name=spec['name'], color=spec['color'],
                                                 permissions=list(spec['permissions']), position=position,
                                                 is_default=spec['is_default'], created_at=now))
            role_ids[spec['name']] = conn.execute(sa.text(
                "SELECT id FROM roles WHERE org_id = :o AND name = :n"), {"o": org_id, "n": spec['name']}).scalar()
        conn.execute(sa.text("INSERT INTO subscriptions (org_id, plan, period_end, source, created_at) "
                             "VALUES (:o, 'free', NULL, 'free', CURRENT_TIMESTAMP)"), {"o": org_id})
        members = conn.execute(sa.text("SELECT id, role FROM users WHERE org_id = :o ORDER BY id"),
                               {"o": org_id}).all()
        owner_id = next((uid for uid, role in members if role == 'manager'), None)
        for uid, role in members:
            if uid == owner_id:
                conn.execute(sa.text("UPDATE users SET is_owner = 1 WHERE id = :u"), {"u": uid})
                continue
            role_name = 'Manager' if role == 'manager' else 'Member'
            conn.execute(sa.text("INSERT INTO member_roles (org_id, user_id, role_id, created_at) "
                                 "VALUES (:o, :u, :r, CURRENT_TIMESTAMP)"),
                         {"o": org_id, "u": uid, "r": role_ids[role_name]})


def downgrade() -> None:
    """Downgrade schema. Accounts, sessions, roles, invites and plans are removed;
    members get placeholder demo keys (member-<id>) and manager/employee roles back."""
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('role', sa.VARCHAR(length=20), nullable=False, server_default='employee'))
        batch_op.add_column(sa.Column('demo_key', sa.VARCHAR(length=50), nullable=False, server_default=''))
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE users SET demo_key = 'member-' || id"))
    conn.execute(sa.text(
        "UPDATE users SET role = 'manager' WHERE is_owner = 1 OR id IN ("
        "SELECT mr.user_id FROM member_roles mr JOIN roles r ON r.id = mr.role_id WHERE r.name IN ('Admin', 'Manager'))"))
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_constraint('fk_users_account_id_accounts', type_='foreignkey')
        batch_op.drop_index('uq_users_org_account')
        batch_op.drop_index(batch_op.f('ix_users_account_id'))
        batch_op.create_index(batch_op.f('ix_users_demo_key'), ['demo_key'], unique=1)
        batch_op.drop_column('status')
        batch_op.drop_column('is_owner')
        batch_op.drop_column('account_id')

    with op.batch_alter_table('member_roles', schema=None) as batch_op:
        batch_op.drop_index('uq_member_roles_user_role')
        batch_op.drop_index(batch_op.f('ix_member_roles_user_id'))
        batch_op.drop_index(batch_op.f('ix_member_roles_role_id'))
        batch_op.drop_index(batch_op.f('ix_member_roles_org_id'))

    op.drop_table('member_roles')
    with op.batch_alter_table('invites', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_invites_org_id'))
        batch_op.drop_index(batch_op.f('ix_invites_code_hash'))

    op.drop_table('invites')
    with op.batch_alter_table('usage_counters', schema=None) as batch_op:
        batch_op.drop_index('uq_usage_org_metric_period')
        batch_op.drop_index(batch_op.f('ix_usage_counters_org_id'))

    op.drop_table('usage_counters')
    with op.batch_alter_table('subscriptions', schema=None) as batch_op:
        batch_op.drop_index('uq_subscriptions_org')
        batch_op.drop_index(batch_op.f('ix_subscriptions_org_id'))

    op.drop_table('subscriptions')
    with op.batch_alter_table('roles', schema=None) as batch_op:
        batch_op.drop_index('uq_roles_org_name')
        batch_op.drop_index(batch_op.f('ix_roles_org_id'))

    op.drop_table('roles')
    with op.batch_alter_table('licences', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_licences_code_hash'))

    op.drop_table('licences')
    with op.batch_alter_table('auth_sessions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_auth_sessions_token_hash'))
        batch_op.drop_index(batch_op.f('ix_auth_sessions_account_id'))

    op.drop_table('auth_sessions')
    with op.batch_alter_table('accounts', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_accounts_email'))

    op.drop_table('accounts')
