import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../main.dart';
import '../services/api.dart';

/// Phone + OTP. There is no email field anywhere in this app on purpose:
/// the audience does not use email, and a phone number is the identity every
/// Uzbek service already keys on.
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _phone = TextEditingController();
  final _code = TextEditingController();
  final _name = TextEditingController();

  bool _codeSent = false;
  bool _busy = false;
  String? _error;
  String? _debugCode;

  @override
  void dispose() {
    _phone.dispose();
    _code.dispose();
    _name.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } on OfflineException {
      setState(() => _error = 'Internet aloqasi yoʻq. Qayta urinib koʻring.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('Tayyor', style: theme.textTheme.displaySmall?.copyWith(
                        fontWeight: FontWeight.w700,
                        color: theme.colorScheme.primary,
                      )),
                  const SizedBox(height: 8),
                  Text(
                    'Imtihonga pul toʻlashdan oldin tayyormisiz — bilib oling.',
                    style: theme.textTheme.bodyLarge?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                  ),
                  const SizedBox(height: 32),
                  TextField(
                    controller: _phone,
                    enabled: !_codeSent,
                    keyboardType: TextInputType.phone,
                    inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9+ ()-]'))],
                    decoration: const InputDecoration(
                      labelText: 'Telefon raqam',
                      prefixText: '+998 ',
                      border: OutlineInputBorder(),
                      hintText: '90 123 45 67',
                    ),
                  ),
                  if (_codeSent) ...[
                    const SizedBox(height: 12),
                    TextField(
                      controller: _code,
                      keyboardType: TextInputType.number,
                      maxLength: 6,
                      decoration: const InputDecoration(
                        labelText: 'SMS kod',
                        border: OutlineInputBorder(),
                        counterText: '',
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _name,
                      textCapitalization: TextCapitalization.words,
                      decoration: const InputDecoration(
                        labelText: 'Ismingiz (ixtiyoriy)',
                        border: OutlineInputBorder(),
                      ),
                    ),
                  ],
                  if (_debugCode != null && _debugCode!.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    // Dev builds only: the server echoes the code so the loop
                    // is testable without an SMS gateway contract.
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: theme.colorScheme.secondaryContainer,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Text('DEV kod: $_debugCode',
                          style: theme.textTheme.bodySmall, textAlign: TextAlign.center),
                    ),
                  ],
                  if (_error != null) ...[
                    const SizedBox(height: 12),
                    Text(_error!, style: TextStyle(color: theme.colorScheme.error)),
                  ],
                  const SizedBox(height: 20),
                  FilledButton(
                    onPressed: _busy
                        ? null
                        : () => _run(() async {
                              if (!_codeSent) {
                                final code = await state.requestOtp(_phone.text);
                                setState(() {
                                  _codeSent = true;
                                  _debugCode = code;
                                });
                              } else {
                                await state.verifyOtp(
                                  _phone.text,
                                  _code.text,
                                  displayName: _name.text.trim().isEmpty ? null : _name.text.trim(),
                                );
                              }
                            }),
                    child: _busy
                        ? const SizedBox(
                            height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2))
                        : Text(_codeSent ? 'Kirish' : 'Kod olish'),
                  ),
                  if (_codeSent)
                    TextButton(
                      onPressed: _busy
                          ? null
                          : () => setState(() {
                                _codeSent = false;
                                _code.clear();
                                _debugCode = null;
                              }),
                      child: const Text('Raqamni oʻzgartirish'),
                    ),
                  const SizedBox(height: 24),
                  Text(
                    'Birinchi sinov testi bepul.',
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
