import click
from flask import current_app
from flask.cli import with_appcontext
from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateColumn

from extensions import db
from models import Product, User, ROLE_ADMIN


def _ensure_product_image_columns():
    with db.engine.begin() as connection:
        existing_columns = {
            column["name"] for column in inspect(connection).get_columns("products")
        }
        for column_name in ("image_data", "image_mimetype"):
            if column_name in existing_columns:
                continue
            column = Product.__table__.columns[column_name]
            definition = CreateColumn(column).compile(dialect=connection.dialect)
            connection.execute(
                text(f"ALTER TABLE products ADD COLUMN {definition}")
            )


@click.command("init-db")
@with_appcontext
def init_db():
    """Initialise la base de données et crée un administrateur configuré."""
    db.create_all()
    _ensure_product_image_columns()

    admin_email = current_app.config["ADMIN_EMAIL"].strip().lower()
    admin_password = current_app.config["ADMIN_PASSWORD"]
    if "@" not in admin_email:
        raise click.ClickException("ADMIN_EMAIL doit être une adresse email valide.")
    legacy_admin = User.query.filter_by(email="admin@local").first()

    # Les anciennes installations ont pu créer ce compte avec le mot de passe public « admin ».
    if legacy_admin and legacy_admin.check_password("admin"):
        if len(admin_password) < 12:
            raise click.ClickException(
                "Un ancien compte admin utilise encore le mot de passe public. "
                "Définissez ADMIN_PASSWORD (12 caractères minimum) puis relancez init-db."
            )
        legacy_admin.set_password(admin_password)
        db.session.commit()
        click.echo("Ancien mot de passe administrateur remplacé.")
        return

    if not admin_password:
        click.echo(
            "Base initialisée. Aucun administrateur créé : définissez ADMIN_PASSWORD "
            "(12 caractères minimum), puis relancez init-db."
        )
        return
    if len(admin_password) < 12:
        raise click.ClickException("ADMIN_PASSWORD doit contenir au moins 12 caractères.")

    if User.query.filter_by(email=admin_email).first():
        click.echo("Un compte existe déjà pour ADMIN_EMAIL ; aucun changement effectué.")
        return

    admin = User(name="Admin", email=admin_email, role=ROLE_ADMIN)
    admin.set_password(admin_password)
    db.session.add(admin)
    db.session.commit()
    click.echo(f"Administrateur créé pour {admin_email}.")
