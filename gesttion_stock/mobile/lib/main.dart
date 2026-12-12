import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api_client.dart';
import 'models.dart';

const _apiUrlKey = 'api_base_url';
const _tokenKey = 'access_token';
const _userIdKey = 'user_id';
const _userNameKey = 'user_name';
const _userRoleKey = 'user_role';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const GestionStockApp());
}

class GestionStockApp extends StatefulWidget {
  const GestionStockApp({super.key});

  @override
  State<GestionStockApp> createState() => _GestionStockAppState();
}

class _GestionStockAppState extends State<GestionStockApp> {
  static const _storage = FlutterSecureStorage();

  StockApi? _api;
  UserSession? _session;
  String? _savedApiUrl;
  String? _startupError;
  String? _notice;
  bool _ready = false;

  @override
  void initState() {
    super.initState();
    _restoreSession();
  }

  Future<void> _restoreSession() async {
    try {
      final values = await Future.wait([
        _storage.read(key: _apiUrlKey),
        _storage.read(key: _tokenKey),
        _storage.read(key: _userIdKey),
        _storage.read(key: _userNameKey),
        _storage.read(key: _userRoleKey),
      ]);
      final apiUrl = values[0];
      final token = values[1];
      final id = int.tryParse(values[2] ?? '');
      final name = values[3];
      final role = values[4];
      _savedApiUrl = apiUrl;

      if (apiUrl != null &&
          token != null &&
          id != null &&
          name != null &&
          role != null) {
        _session = UserSession(
          id: id,
          name: name,
          role: role,
          accessToken: token,
        );
        _api = StockApi(baseUrl: apiUrl, accessToken: token);
      } else if (token != null) {
        await _clearStoredSession();
      }
    } on PlatformException {
      _startupError =
          'Impossible de lire la session sécurisée sur cet appareil.';
    } finally {
      if (mounted) {
        setState(() => _ready = true);
      }
    }
  }

  Future<void> _saveSession(String apiUrl, UserSession session) async {
    await _storage.write(key: _apiUrlKey, value: apiUrl);
    await _storage.write(key: _tokenKey, value: session.accessToken);
    await _storage.write(key: _userIdKey, value: session.id.toString());
    await _storage.write(key: _userNameKey, value: session.name);
    await _storage.write(key: _userRoleKey, value: session.role);
  }

  Future<void> _clearStoredSession() async {
    await _storage.delete(key: _tokenKey);
    await _storage.delete(key: _userIdKey);
    await _storage.delete(key: _userNameKey);
    await _storage.delete(key: _userRoleKey);
  }

  Future<void> _signIn(String apiUrl, String email, String password) async {
    final api = StockApi(baseUrl: apiUrl);
    try {
      final session = await api.login(email, password);
      await _saveSession(apiUrl, session);
      _api?.close();
      if (!mounted) {
        api.close();
        return;
      }
      setState(() {
        _savedApiUrl = apiUrl;
        _api = StockApi(baseUrl: apiUrl, accessToken: session.accessToken);
        _session = session;
        _notice = null;
      });
      api.close();
    } on ApiException {
      api.close();
      rethrow;
    } on PlatformException {
      api.close();
      rethrow;
    }
  }

  Future<void> _signOut() async {
    String? notice;
    try {
      await _api?.logout();
    } on ApiException catch (error) {
      notice = 'Déconnexion locale effectuée. ${error.message}';
    } finally {
      _api?.close();
      try {
        await _clearStoredSession();
      } on PlatformException {
        notice = 'Impossible d’effacer la session sécurisée de cet appareil.';
      }
      if (mounted) {
        setState(() {
          _api = null;
          _session = null;
          _notice = notice;
        });
      }
    }
  }

  Future<void> _expireSession() async {
    _api?.close();
    try {
      await _clearStoredSession();
    } on PlatformException {
      _notice = 'La session a expiré, mais son effacement a échoué.';
    }
    if (mounted) {
      setState(() {
        _api = null;
        _session = null;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Gestion Stock',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF16845B),
          brightness: Brightness.light,
        ),
        useMaterial3: true,
        scaffoldBackgroundColor: const Color(0xFFF7F9F8),
        inputDecorationTheme: const InputDecorationTheme(
          border: OutlineInputBorder(),
        ),
      ),
      home: !_ready
          ? const _LoadingPage()
          : _startupError != null
              ? _StartupErrorPage(message: _startupError!)
              : _session == null || _api == null
                  ? LoginPage(
                      initialApiUrl: _savedApiUrl ?? '',
                      notice: _notice,
                      onLogin: _signIn,
                    )
                  : DashboardPage(
                      api: _api!,
                      session: _session!,
                      onLogout: _signOut,
                      onSessionExpired: _expireSession,
                    ),
    );
  }
}

class _LoadingPage extends StatelessWidget {
  const _LoadingPage();

  @override
  Widget build(BuildContext context) {
    return const Scaffold(body: Center(child: CircularProgressIndicator()));
  }
}

class _StartupErrorPage extends StatelessWidget {
  const _StartupErrorPage({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Text(message, textAlign: TextAlign.center),
        ),
      ),
    );
  }
}

class LoginPage extends StatefulWidget {
  const LoginPage({
    required this.initialApiUrl,
    required this.onLogin,
    this.notice,
    super.key,
  });

  final String initialApiUrl;
  final String? notice;
  final Future<void> Function(String apiUrl, String email, String password)
      onLogin;

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _formKey = GlobalKey<FormState>();
  late final _apiUrlController = TextEditingController(
    text: widget.initialApiUrl,
  );
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _apiUrlController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  String? _validateApiUrl(String? value) {
    final uri = Uri.tryParse(value?.trim() ?? '');
    if (uri == null ||
        !{'http', 'https'}.contains(uri.scheme.toLowerCase()) ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty ||
        uri.hasQuery ||
        uri.hasFragment) {
      return 'Saisissez une adresse complète, par exemple https://stock.exemple.com';
    }
    return null;
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });

    try {
      await widget.onLogin(
        _apiUrlController.text.trim().replaceFirst(RegExp(r'/+$'), ''),
        _emailController.text.trim(),
        _passwordController.text,
      );
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } on PlatformException {
      if (mounted) {
        setState(() => _error = 'Impossible de sauvegarder la session sécurisée.');
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Icon(
                      Icons.inventory_2_outlined,
                      size: 56,
                      color: Color(0xFF16845B),
                    ),
                    const SizedBox(height: 16),
                    Text(
                      'Gestion Stock',
                      style: theme.textTheme.headlineMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'Connectez-vous à votre espace de gestion.',
                      style: theme.textTheme.bodyLarge,
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 28),
                    if (widget.notice != null) ...[
                      _Notice(message: widget.notice!),
                      const SizedBox(height: 16),
                    ],
                    TextFormField(
                      controller: _apiUrlController,
                      keyboardType: TextInputType.url,
                      autocorrect: false,
                      textInputAction: TextInputAction.next,
                      decoration: const InputDecoration(
                        labelText: 'Adresse du serveur',
                        hintText: 'https://stock.exemple.com',
                        prefixIcon: Icon(Icons.dns_outlined),
                      ),
                      validator: _validateApiUrl,
                    ),
                    const SizedBox(height: 14),
                    TextFormField(
                      controller: _emailController,
                      keyboardType: TextInputType.emailAddress,
                      autocorrect: false,
                      textInputAction: TextInputAction.next,
                      decoration: const InputDecoration(
                        labelText: 'Adresse e-mail',
                        prefixIcon: Icon(Icons.email_outlined),
                      ),
                      validator: (value) => value == null || value.trim().isEmpty
                          ? 'Saisissez votre adresse e-mail.'
                          : null,
                    ),
                    const SizedBox(height: 14),
                    TextFormField(
                      controller: _passwordController,
                      obscureText: true,
                      textInputAction: TextInputAction.done,
                      onFieldSubmitted: (_) => _submit(),
                      decoration: const InputDecoration(
                        labelText: 'Mot de passe',
                        prefixIcon: Icon(Icons.lock_outline),
                      ),
                      validator: (value) => value == null || value.isEmpty
                          ? 'Saisissez votre mot de passe.'
                          : null,
                    ),
                    if (_error != null) ...[
                      const SizedBox(height: 14),
                      _Notice(message: _error!, isError: true),
                    ],
                    const SizedBox(height: 22),
                    FilledButton(
                      onPressed: _busy ? null : _submit,
                      child: Padding(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        child: _busy
                            ? const SizedBox(
                                width: 21,
                                height: 21,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : const Text('Se connecter'),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Text(
                      'Utilisez une adresse HTTPS en production. '
                      'Pour l’émulateur Android, l’adresse locale habituelle '
                      'est http://10.0.2.2:5000.',
                      style: theme.textTheme.bodySmall,
                      textAlign: TextAlign.center,
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class DashboardPage extends StatefulWidget {
  const DashboardPage({
    required this.api,
    required this.session,
    required this.onLogout,
    required this.onSessionExpired,
    super.key,
  });

  final StockApi api;
  final UserSession session;
  final Future<void> Function() onLogout;
  final Future<void> Function() onSessionExpired;

  @override
  State<DashboardPage> createState() => _DashboardPageState();
}

class _DashboardPageState extends State<DashboardPage> {
  int _selectedIndex = 0;
  bool _loading = true;
  bool _checkingOut = false;
  String? _error;
  List<StockProduct> _products = [];
  List<StockOrder> _orders = [];
  final Map<int, int> _cart = {};

  bool get _isClient => widget.session.role == 'client';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final data = await Future.wait<Object>([
        widget.api.getProducts(),
        widget.api.getOrders(),
      ]);
      if (!mounted) return;
      setState(() {
        _products = data[0] as List<StockProduct>;
        _orders = data[1] as List<StockOrder>;
      });
    } on ApiException catch (error) {
      if (error.statusCode == 401) {
        await widget.onSessionExpired();
        return;
      }
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _showMessage(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  StockProduct? _productById(int id) {
    for (final product in _products) {
      if (product.id == id) return product;
    }
    return null;
  }

  void _addToCart(StockProduct product) {
    final quantity = _cart[product.id] ?? 0;
    if (quantity >= product.stock) {
      _showMessage('La quantité maximale en stock est déjà dans le panier.');
      return;
    }
    setState(() => _cart[product.id] = quantity + 1);
  }

  void _changeQuantity(int productId, int change) {
    final product = _productById(productId);
    final next = (_cart[productId] ?? 0) + change;
    setState(() {
      if (next <= 0 || product == null) {
        _cart.remove(productId);
      } else if (next <= product.stock) {
        _cart[productId] = next;
      }
    });
  }

  double get _cartTotal {
    var total = 0.0;
    for (final entry in _cart.entries) {
      final product = _productById(entry.key);
      if (product != null) total += product.price * entry.value;
    }
    return total;
  }

  Future<void> _checkout() async {
    if (_cart.isEmpty || _checkingOut) return;
    setState(() {
      _checkingOut = true;
      _error = null;
    });
    try {
      final result = await widget.api.createOrder(_cart);
      if (!mounted) return;
      setState(() {
        _cart.clear();
        _selectedIndex = 2;
      });

      final uri = Uri.tryParse(result.paymentUrl);
      if (uri == null ||
          uri.scheme != 'https' ||
          uri.host.isEmpty) {
        throw const ApiException('Le lien de paiement reçu est invalide.');
      }
      final opened = await launchUrl(
        uri,
        mode: LaunchMode.externalApplication,
      );
      if (!mounted) return;
      if (!opened) {
        _showMessage(
          'Commande créée, mais le lien de paiement n’a pas pu être ouvert.',
        );
      }
      await _load();
    } on ApiException catch (error) {
      if (error.statusCode == 401) {
        await widget.onSessionExpired();
        return;
      }
      if (mounted) _showMessage(error.message);
    } on PlatformException {
      if (mounted) {
        _showMessage('Impossible d’ouvrir le paiement sur cet appareil.');
      }
    } finally {
      if (mounted) setState(() => _checkingOut = false);
    }
  }

  Future<void> _verifyPayment(StockOrder order) async {
    try {
      final status = await widget.api.verifyPayment(order.id);
      if (!mounted) return;
      _showMessage('Statut de la commande : ${_statusLabel(status)}');
      await _load();
    } on ApiException catch (error) {
      if (error.statusCode == 401) {
        await widget.onSessionExpired();
        return;
      }
      if (mounted) _showMessage(error.message);
    }
  }

  String _statusLabel(String status) {
    switch (status) {
      case 'payee':
        return 'payée';
      case 'paiement_en_attente':
        return 'paiement en attente';
      case 'paiement_echoue':
        return 'paiement échoué';
      case 'paiement_a_verifier':
        return 'paiement à vérifier';
      case 'en_cours':
        return 'en cours';
      default:
        return status.replaceAll('_', ' ');
    }
  }

  Widget _buildProducts() {
    if (_products.isEmpty) {
      return const _EmptyState(
        icon: Icons.inventory_2_outlined,
        message: 'Aucun produit disponible.',
      );
    }

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _products.length,
        separatorBuilder: (_, __) => const SizedBox(height: 10),
        itemBuilder: (context, index) {
          final product = _products[index];
          return Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                children: [
                  const CircleAvatar(
                    child: Icon(Icons.inventory_2_outlined),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          product.name,
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 4),
                        Text('${product.sku} · Stock : ${product.stock}'),
                        const SizedBox(height: 4),
                        Text(
                          '${product.price.toStringAsFixed(0)} FCFA',
                          style: const TextStyle(fontWeight: FontWeight.w700),
                        ),
                      ],
                    ),
                  ),
                  if (_isClient)
                    IconButton.filledTonal(
                      tooltip: 'Ajouter au panier',
                      onPressed: product.stock > (_cart[product.id] ?? 0)
                          ? () => _addToCart(product)
                          : null,
                      icon: const Icon(Icons.add_shopping_cart),
                    ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildCart() {
    if (!_isClient) {
      return const _EmptyState(
        icon: Icons.lock_outline,
        message: 'Seuls les comptes clients peuvent passer commande.',
      );
    }
    if (_cart.isEmpty) {
      return const _EmptyState(
        icon: Icons.shopping_cart_outlined,
        message: 'Votre panier est vide.',
      );
    }

    final items = _cart.entries.toList();
    return Column(
      children: [
        Expanded(
          child: ListView.separated(
            padding: const EdgeInsets.all(16),
            itemCount: items.length,
            separatorBuilder: (_, __) => const SizedBox(height: 10),
            itemBuilder: (context, index) {
              final entry = items[index];
              final product = _productById(entry.key);
              if (product == null) return const SizedBox.shrink();
              return Card(
                child: ListTile(
                  title: Text(product.name),
                  subtitle: Text(
                    '${product.price.toStringAsFixed(0)} FCFA l’unité',
                  ),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      IconButton(
                        tooltip: 'Retirer un article',
                        onPressed: () => _changeQuantity(product.id, -1),
                        icon: const Icon(Icons.remove_circle_outline),
                      ),
                      Text('${entry.value}'),
                      IconButton(
                        tooltip: 'Ajouter un article',
                        onPressed: entry.value < product.stock
                            ? () => _changeQuantity(product.id, 1)
                            : null,
                        icon: const Icon(Icons.add_circle_outline),
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
        ),
        SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  'Total : ${_cartTotal.toStringAsFixed(0)} FCFA',
                  style: Theme.of(context).textTheme.titleLarge,
                  textAlign: TextAlign.end,
                ),
                const SizedBox(height: 12),
                FilledButton.icon(
                  onPressed: _checkingOut ? null : _checkout,
                  icon: _checkingOut
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.payment),
                  label: Text(
                    _checkingOut ? 'Préparation…' : 'Commander et payer',
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildOrders() {
    if (_orders.isEmpty) {
      return const _EmptyState(
        icon: Icons.receipt_long_outlined,
        message: 'Aucune commande pour le moment.',
      );
    }

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.all(16),
        itemCount: _orders.length,
        separatorBuilder: (_, __) => const SizedBox(height: 10),
        itemBuilder: (context, index) {
          final order = _orders[index];
          final waiting = order.status == 'paiement_en_attente';
          return Card(
            child: ExpansionTile(
              title: Text('Commande #${order.id}'),
              subtitle: Text(
                '${_statusLabel(order.status)} · '
                '${order.total.toStringAsFixed(0)} FCFA',
              ),
              children: [
                for (final item in order.items)
                  ListTile(
                    dense: true,
                    title: Text(item.productName),
                    trailing: Text(
                      '${item.quantity} × ${item.unitPrice.toStringAsFixed(0)}',
                    ),
                  ),
                if (order.paymentStatus != null)
                  ListTile(
                    dense: true,
                    title: const Text('Paiement'),
                    trailing: Text(_statusLabel(order.paymentStatus!)),
                  ),
                if (waiting)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                    child: OutlinedButton.icon(
                      onPressed: () => _verifyPayment(order),
                      icon: const Icon(Icons.refresh),
                      label: const Text('Vérifier le paiement'),
                    ),
                  ),
              ],
            ),
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final titles = ['Produits', 'Panier', 'Commandes'];
    final pages = [_buildProducts(), _buildCart(), _buildOrders()];

    return Scaffold(
      appBar: AppBar(
        title: Text(titles[_selectedIndex]),
        actions: [
          IconButton(
            tooltip: 'Actualiser',
            onPressed: _loading ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
          PopupMenuButton<String>(
            tooltip: 'Compte',
            onSelected: (value) {
              if (value == 'logout') widget.onLogout();
            },
            itemBuilder: (context) => [
              PopupMenuItem(
                enabled: false,
                child: Text('${widget.session.name} · ${widget.session.role}'),
              ),
              const PopupMenuItem(
                value: 'logout',
                child: Text('Déconnexion'),
              ),
            ],
          ),
        ],
      ),
      body: _loading && _products.isEmpty && _orders.isEmpty
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? _LoadError(message: _error!, onRetry: _load)
              : pages[_selectedIndex],
      bottomNavigationBar: NavigationBar(
        selectedIndex: _selectedIndex,
        onDestinationSelected: (index) {
          setState(() => _selectedIndex = index);
        },
        destinations: [
          const NavigationDestination(
            icon: Icon(Icons.inventory_2_outlined),
            label: 'Produits',
          ),
          NavigationDestination(
            icon: _cart.isEmpty
                ? const Icon(Icons.shopping_cart_outlined)
                : Badge(
                    label: Text('${_cart.values.fold<int>(0, (a, b) => a + b)}'),
                    child: const Icon(Icons.shopping_cart_outlined),
                  ),
            label: 'Panier',
          ),
          const NavigationDestination(
            icon: Icon(Icons.receipt_long_outlined),
            label: 'Commandes',
          ),
        ],
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice({required this.message, this.isError = false});

  final String message;
  final bool isError;

  @override
  Widget build(BuildContext context) {
    final color = isError
        ? Theme.of(context).colorScheme.errorContainer
        : Theme.of(context).colorScheme.secondaryContainer;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: color,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Text(message),
    );
  }
}

class _EmptyState extends StatelessWidget {
  const _EmptyState({required this.icon, required this.message});

  final IconData icon;
  final String message;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 48, color: Theme.of(context).colorScheme.primary),
            const SizedBox(height: 12),
            Text(message, textAlign: TextAlign.center),
          ],
        ),
      ),
    );
  }
}

class _LoadError extends StatelessWidget {
  const _LoadError({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh),
              label: const Text('Réessayer'),
            ),
          ],
        ),
      ),
    );
  }
}
