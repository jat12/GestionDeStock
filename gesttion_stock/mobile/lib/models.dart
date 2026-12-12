class UserSession {
  const UserSession({
    required this.id,
    required this.name,
    required this.role,
    required this.accessToken,
  });

  final int id;
  final String name;
  final String role;
  final String accessToken;

  factory UserSession.fromLogin(Map<String, dynamic> json) {
    final user = json['user'];
    if (user is! Map<String, dynamic> ||
        user['id'] is! int ||
        user['name'] is! String ||
        user['role'] is! String ||
        json['access_token'] is! String) {
      throw const FormatException('Réponse de connexion invalide.');
    }

    return UserSession(
      id: user['id'] as int,
      name: user['name'] as String,
      role: user['role'] as String,
      accessToken: json['access_token'] as String,
    );
  }
}

class StockProduct {
  const StockProduct({
    required this.id,
    required this.sku,
    required this.name,
    required this.price,
    required this.stock,
  });

  final int id;
  final String sku;
  final String name;
  final double price;
  final int stock;

  factory StockProduct.fromJson(Map<String, dynamic> json) {
    if (json['id'] is! int ||
        json['sku'] is! String ||
        json['name'] is! String ||
        json['price'] is! num ||
        json['stock'] is! int) {
      throw const FormatException('Données produit invalides.');
    }

    return StockProduct(
      id: json['id'] as int,
      sku: json['sku'] as String,
      name: json['name'] as String,
      price: (json['price'] as num).toDouble(),
      stock: json['stock'] as int,
    );
  }
}

class StockOrderItem {
  const StockOrderItem({
    required this.productName,
    required this.quantity,
    required this.unitPrice,
  });

  final String productName;
  final int quantity;
  final double unitPrice;

  factory StockOrderItem.fromJson(Map<String, dynamic> json) {
    if (json['product_name'] is! String ||
        json['quantity'] is! int ||
        json['unit_price'] is! num) {
      throw const FormatException('Ligne de commande invalide.');
    }

    return StockOrderItem(
      productName: json['product_name'] as String,
      quantity: json['quantity'] as int,
      unitPrice: (json['unit_price'] as num).toDouble(),
    );
  }
}

class StockOrder {
  const StockOrder({
    required this.id,
    required this.status,
    required this.total,
    required this.createdAt,
    required this.items,
    this.paymentStatus,
  });

  final int id;
  final String status;
  final double total;
  final DateTime? createdAt;
  final List<StockOrderItem> items;
  final String? paymentStatus;

  factory StockOrder.fromJson(Map<String, dynamic> json) {
    final rawItems = json['items'];
    if (json['id'] is! int ||
        json['status'] is! String ||
        json['total'] is! num ||
        rawItems is! List) {
      throw const FormatException('Données de commande invalides.');
    }

    final createdAtValue = json['created_at'];
    final paymentStatusValue = json['payment_status'];
    if (createdAtValue != null && createdAtValue is! String) {
      throw const FormatException('Date de commande invalide.');
    }
    if (paymentStatusValue != null && paymentStatusValue is! String) {
      throw const FormatException('Statut de paiement invalide.');
    }

    return StockOrder(
      id: json['id'] as int,
      status: json['status'] as String,
      total: (json['total'] as num).toDouble(),
      createdAt: createdAtValue == null
          ? null
          : DateTime.tryParse(createdAtValue as String),
      paymentStatus: paymentStatusValue as String?,
      items: rawItems.map((item) {
        if (item is! Map<String, dynamic>) {
          throw const FormatException('Ligne de commande invalide.');
        }
        return StockOrderItem.fromJson(item);
      }).toList(),
    );
  }
}

class CheckoutResult {
  const CheckoutResult({required this.order, required this.paymentUrl});

  final StockOrder order;
  final String paymentUrl;
}
