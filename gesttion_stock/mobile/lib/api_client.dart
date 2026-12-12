import 'dart:convert';

import 'package:http/http.dart' as http;

import 'models.dart';

class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

class StockApi {
  StockApi({
    required String baseUrl,
    this.accessToken,
    http.Client? client,
  })  : baseUrl = baseUrl.replaceFirst(RegExp(r'/+$'), ''),
        _client = client ?? http.Client();

  final String baseUrl;
  final String? accessToken;
  final http.Client _client;

  Uri _uri(String path) => Uri.parse('$baseUrl/api/v1$path');

  Map<String, String> _headers({bool authenticated = true}) {
    final headers = <String, String>{'Accept': 'application/json'};
    if (authenticated && accessToken != null) {
      headers['Authorization'] = 'Bearer $accessToken';
    }
    return headers;
  }

  Future<Map<String, dynamic>> _request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    bool authenticated = true,
  }) async {
    final headers = _headers(authenticated: authenticated);
    if (body != null) {
      headers['Content-Type'] = 'application/json';
    }

    late final http.Response response;
    try {
      final uri = _uri(path);
      final encodedBody = body == null ? null : jsonEncode(body);
      switch (method) {
        case 'GET':
          response = await _client.get(uri, headers: headers);
          break;
        case 'POST':
          response = await _client.post(
            uri,
            headers: headers,
            body: encodedBody,
          );
          break;
        default:
          throw ArgumentError.value(method, 'method', 'Méthode non supportée');
      }
    } on http.ClientException {
      throw const ApiException(
        'Connexion impossible. Vérifiez l’adresse du serveur et votre réseau.',
      );
    }

    dynamic decoded;
    try {
      decoded = jsonDecode(response.body);
    } on FormatException {
      throw ApiException(
        response.statusCode >= 200 && response.statusCode < 300
            ? 'Réponse JSON invalide du serveur.'
            : 'Erreur HTTP ${response.statusCode}.',
        statusCode: response.statusCode,
      );
    }

    if (response.statusCode < 200 || response.statusCode >= 300) {
      final message = decoded is Map<String, dynamic> &&
              decoded['error'] is String
          ? decoded['error'] as String
          : 'Erreur HTTP ${response.statusCode}.';
      throw ApiException(message, statusCode: response.statusCode);
    }
    if (decoded is! Map<String, dynamic>) {
      throw const ApiException('Format de réponse serveur invalide.');
    }
    return decoded;
  }

  Future<UserSession> login(String email, String password) async {
    final response = await _request(
      'POST',
      '/auth/login',
      authenticated: false,
      body: {'email': email, 'password': password},
    );
    try {
      return UserSession.fromLogin(response);
    } on FormatException catch (error) {
      throw ApiException(error.message);
    }
  }

  Future<void> logout() async {
    await _request('POST', '/auth/logout');
  }

  Future<List<StockProduct>> getProducts() async {
    final response = await _request('GET', '/products');
    final products = response['products'];
    if (products is! List) {
      throw const ApiException('La liste des produits est invalide.');
    }
    return products.map<StockProduct>((product) {
      if (product is! Map<String, dynamic>) {
        throw const ApiException('Données produit invalides.');
      }
      try {
        return StockProduct.fromJson(product);
      } on FormatException catch (error) {
        throw ApiException(error.message);
      }
    }).toList();
  }

  Future<List<StockOrder>> getOrders() async {
    final response = await _request('GET', '/orders');
    final orders = response['orders'];
    if (orders is! List) {
      throw const ApiException('La liste des commandes est invalide.');
    }
    return orders.map<StockOrder>((order) {
      if (order is! Map<String, dynamic>) {
        throw const ApiException('Données de commande invalides.');
      }
      try {
        return StockOrder.fromJson(order);
      } on FormatException catch (error) {
        throw ApiException(error.message);
      }
    }).toList();
  }

  Future<CheckoutResult> createOrder(Map<int, int> quantities) async {
    final response = await _request(
      'POST',
      '/orders',
      body: {
        'items': quantities.entries
            .map((entry) => {
                  'product_id': entry.key,
                  'quantity': entry.value,
                })
            .toList(),
      },
    );
    final orderJson = response['order'];
    final paymentUrl = response['payment_url'];
    if (orderJson is! Map<String, dynamic> || paymentUrl is! String) {
      throw const ApiException('Réponse de paiement invalide.');
    }
    try {
      return CheckoutResult(
        order: StockOrder.fromJson(orderJson),
        paymentUrl: paymentUrl,
      );
    } on FormatException catch (error) {
      throw ApiException(error.message);
    }
  }

  Future<String> verifyPayment(int orderId) async {
    final response = await _request(
      'POST',
      '/orders/$orderId/verify-payment',
    );
    if (response['status'] is! String) {
      throw const ApiException('Statut de paiement invalide.');
    }
    return response['status'] as String;
  }

  void close() => _client.close();
}
