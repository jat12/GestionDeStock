import click
from flask.cli import with_appcontext

from .database import get_db
from .demo import seed_demo_data


@click.command("whatsapp-demo")
@with_appcontext
def whatsapp_demo():
    """Insère des messages WhatsApp de démonstration."""
    created = seed_demo_data()
    click.echo(f"{created} message(s) de démonstration traité(s).")


@click.command("whatsapp-reset")
@with_appcontext
def whatsapp_reset():
    """Vide les messages, tickets et clients de l’agent."""
    db = get_db()
    db.execute("DELETE FROM tickets")
    db.execute("DELETE FROM messages")
    db.execute("DELETE FROM customers")
    db.commit()
    click.echo("Données WhatsApp réinitialisées.")
