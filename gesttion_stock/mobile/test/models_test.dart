import 'package:flutter_test/flutter_test.dart';
import 'package:gestion_stock_mobile/models.dart';

void main() {
  test('parses product prices returned as JSON numbers', () {
    final product = StockProduct.fromJson({
      'id': 8,
      'sku': 'SKU-8',
      'name': 'Clavier',
      'price': 12500,
      'stock': 3,
    });

    expect(product.price, 12500.0);
    expect(product.stock, 3);
  });

  test('parses an order with optional payment metadata', () {
    final order = StockOrder.fromJson({
      'id': 42,
      'status': 'paiement_en_attente',
      'total': 12500,
      'created_at': '2026-12-12T10:00:00',
      'payment_status': 'pending',
      'items': [
        {
          'product_name': 'Clavier',
          'quantity': 1,
          'unit_price': 12500,
        },
      ],
    });

    expect(order.id, 42);
    expect(order.items.single.productName, 'Clavier');
    expect(order.paymentStatus, 'pending');
    expect(order.createdAt, isNotNull);
  });

  test('rejects malformed product data', () {
    expect(
      () => StockProduct.fromJson({'id': '8'}),
      throwsA(isA<FormatException>()),
    );
  });
}
