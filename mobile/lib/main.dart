import 'package:flutter/material.dart';

import 'screens/home_screen.dart';
import 'screens/login_screen.dart';
import 'services/api.dart';
import 'services/app_state.dart';

/// Backend base URL. Override for a device build with:
///   flutter run --dart-define=TAYYOR_API=http://192.168.1.5:8000
const _apiBase = String.fromEnvironment(
  'TAYYOR_API',
  // 10.0.2.2 is the host loopback as seen from the Android emulator.
  defaultValue: 'http://10.0.2.2:8000',
);

void main() {
  runApp(TayyorApp(state: AppState(api: ApiClient(baseUrl: _apiBase))));
}

class TayyorApp extends StatefulWidget {
  const TayyorApp({super.key, required this.state});

  final AppState state;

  @override
  State<TayyorApp> createState() => _TayyorAppState();
}

class _TayyorAppState extends State<TayyorApp> {
  @override
  void initState() {
    super.initState();
    widget.state.boot();
  }

  @override
  Widget build(BuildContext context) {
    return AppScope(
      state: widget.state,
      child: AnimatedBuilder(
        animation: widget.state,
        builder: (context, _) {
          return MaterialApp(
            title: 'Tayyor',
            debugShowCheckedModeBanner: false,
            theme: _theme(Brightness.light),
            darkTheme: _theme(Brightness.dark),
            home: widget.state.booting
                ? const Scaffold(body: Center(child: CircularProgressIndicator()))
                : widget.state.signedIn
                    ? const HomeScreen()
                    : const LoginScreen(),
          );
        },
      ),
    );
  }

  ThemeData _theme(Brightness brightness) {
    final scheme = ColorScheme.fromSeed(seedColor: const Color(0xFF1C64D8), brightness: brightness);
    return ThemeData(
      colorScheme: scheme,
      useMaterial3: true,
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size.fromHeight(52),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        ),
      ),
      cardTheme: CardThemeData(
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: BorderSide(color: scheme.outlineVariant),
        ),
      ),
    );
  }
}

/// Minimal InheritedWidget so screens can reach AppState without a DI package.
class AppScope extends InheritedNotifier<AppState> {
  const AppScope({super.key, required AppState state, required super.child})
      : super(notifier: state);

  static AppState of(BuildContext context) {
    final scope = context.dependOnInheritedWidgetOfExactType<AppScope>();
    assert(scope != null, 'AppScope missing from the widget tree');
    return scope!.notifier!;
  }
}
