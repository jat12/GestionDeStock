from io import BytesIO

from flask import abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from config import MAX_PRODUCT_IMAGE_BYTES
from extensions import db
from models import Product, ROLE_ADMIN, ROLE_VENDEUR, StockMovement

from . import products_bp


def is_manager():
    return current_user.is_authenticated and current_user.role in [ROLE_VENDEUR, ROLE_ADMIN]


def _read_product_image():
    image = request.files.get("image")
    if not image or not image.filename:
        return None, None

    image_data = image.stream.read(MAX_PRODUCT_IMAGE_BYTES + 1)
    if not image_data:
        raise ValueError("Le fichier image est vide")
    if len(image_data) > MAX_PRODUCT_IMAGE_BYTES:
        raise ValueError("L’image ne doit pas dépasser 2 Mo")

    signatures = (
        (b"\x89PNG\r\n\x1a\n", "image/png"),
        (b"\xff\xd8\xff", "image/jpeg"),
        (b"GIF87a", "image/gif"),
        (b"GIF89a", "image/gif"),
    )
    for signature, mimetype in signatures:
        if image_data.startswith(signature):
            return image_data, mimetype
    if (
        len(image_data) >= 12
        and image_data[:4] == b"RIFF"
        and image_data[8:12] == b"WEBP"
    ):
        return image_data, "image/webp"
    raise ValueError("Format d’image invalide (PNG, JPEG, GIF ou WebP requis)")


@products_bp.route("/products")
def list_products():
    products = Product.query.order_by(
        Product.created_at.desc(), Product.id.desc()
    ).all()
    return render_template("products.html", products=products)


@products_bp.route("/products/add", methods=["GET", "POST"])
@login_required
def add_product():
    if not is_manager():
        flash("Accès refusé", "danger")
        return redirect(url_for("products.list_products"))

    if request.method == "POST":
        sku = request.form.get("sku", "").strip()
        name = request.form.get("name", "").strip()
        try:
            price = round(float(request.form.get("price", "")), 2)
            stock = int(request.form.get("stock", ""))
        except (TypeError, ValueError):
            flash("Prix ou stock invalide", "danger")
            return render_template("product_form.html")
        if not sku or len(sku) > 80 or not name or len(name) > 200:
            flash("SKU ou nom invalide", "danger")
            return render_template("product_form.html")
        if price < 0 or stock < 0:
            flash("Le prix et le stock doivent être positifs", "danger")
            return render_template("product_form.html")
        if Product.query.filter_by(sku=sku).first():
            flash("Ce SKU existe déjà", "danger")
            return render_template("product_form.html")
        try:
            image_data, image_mimetype = _read_product_image()
        except ValueError as error:
            flash(str(error), "danger")
            return render_template("product_form.html")

        product = Product(
            sku=sku,
            name=name,
            price=price,
            stock=stock,
            image_data=image_data,
            image_mimetype=image_mimetype,
        )
        db.session.add(product)
        # Le stock initial est aussi enregistré pour conserver un historique cohérent.
        db.session.add(
            StockMovement(
                product=product,
                change=product.stock,
                reason="Initial stock",
            )
        )
        db.session.commit()
        flash("Produit ajouté", "success")
        return redirect(url_for("products.list_products"))

    return render_template("product_form.html")


@products_bp.route("/products/<int:pid>/image")
def product_image(pid):
    product = Product.query.get_or_404(pid)
    if not product.image_mimetype:
        abort(404)
    response = send_file(
        BytesIO(product.image_data),
        mimetype=product.image_mimetype,
        download_name=f"product-{product.id}",
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@products_bp.route("/products/<int:pid>/delete", methods=["POST"])
@login_required
def delete_product(pid):
    if not is_manager():
        flash("Accès refusé", "danger")
        return redirect(url_for("products.list_products"))
    product = Product.query.get_or_404(pid)
    try:
        db.session.delete(product)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Ce produit possède des données liées et ne peut pas être supprimé", "danger")
        return redirect(url_for("products.list_products"))
    flash("Produit supprimé", "info")
    return redirect(url_for("products.list_products"))


@products_bp.route("/movements")
@login_required
def movements():
    if not is_manager():
        flash("Accès refusé", "danger")
        return redirect(url_for("index"))
    moves = StockMovement.query.order_by(StockMovement.created_at.desc()).all()
    return render_template("movements.html", moves=moves)
