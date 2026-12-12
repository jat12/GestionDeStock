# Gestion Stock Mobile

Application Flutter pour les clients et le personnel de Gestion Stock. Elle se
connecte aux routes `/api/v1` de l’application Flask.

## Préparer les projets Android et iOS

Installez Flutter, puis exécutez une fois depuis ce dossier :

```sh
bash bootstrap_platforms.sh
flutter pub get
```

Le script génère les dossiers natifs Android et iOS à partir du SDK Flutter
installé, sans remplacer le code de l’application. Pour iOS, la compilation
nécessite macOS et Xcode.

## Compiler Android

Configurez le SDK Android avec `flutter doctor`, puis :

```sh
flutter build apk --release
```

L’APK est créé dans
`build/app/outputs/flutter-apk/app-release.apk`.

## Compiler iOS

Sur un Mac avec Xcode installé :

```sh
flutter build ios --no-codesign
```

Pour signer et distribuer l’app, ouvrez `ios/Runner.xcworkspace` dans Xcode et
choisissez une équipe de signature Apple.

## Connexion au serveur

À la première ouverture, entrez l’URL publique de l’application Flask
(HTTPS recommandé), puis les identifiants d’un compte client. Le serveur doit
être accessible depuis l’appareil et configuré avec les clés de paiement
nécessaires pour passer commande.

Pour l’émulateur Android, `http://10.0.2.2:5000` désigne le port 5000 de la
machine hôte. Un téléphone physique doit utiliser l’adresse IP locale de la
machine ou, de préférence, une URL HTTPS publique.

Le jeton mobile est conservé dans le stockage sécurisé de l’appareil. Les
produits, commandes et liens de paiement sont chargés depuis l’API Flask.
