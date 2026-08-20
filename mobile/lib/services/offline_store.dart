import 'dart:convert';
import 'dart:math';

import 'package:shared_preferences/shared_preferences.dart';

import '../models/models.dart';

/// On-device persistence for the offline exam flow.
///
/// The constraint this exists for: a student in a regional district starts a
/// paper on a usable connection, loses signal for the 45 minutes they are
/// answering, and reconnects afterwards. Nothing in that window may be lost,
/// and the reconnect must not double-submit.
///
/// Three things are stored:
///   * the auth token, so a cold start does not force a re-login;
///   * the active paper, written the moment it is downloaded;
///   * answers, rewritten on every tap, plus a submission key minted once per
///     paper so that every retry of the upload is the *same* submission.
class OfflineStore {
  static const _kToken = 'auth_token';
  static const _kUser = 'auth_user';
  static const _kLocale = 'locale';
  static const _kAttempt = 'active_attempt';
  static const _kAnswers = 'active_answers';
  static const _kSubmissionKey = 'active_submission_key';
  static const _kStartedAt = 'active_started_at';
  static const _kPendingUpload = 'pending_upload';

  SharedPreferences? _prefs;

  Future<SharedPreferences> get _p async => _prefs ??= await SharedPreferences.getInstance();

  // --- Session ---

  Future<String?> readToken() async => (await _p).getString(_kToken);

  Future<void> writeSession(String token, User user) async {
    final p = await _p;
    await p.setString(_kToken, token);
    await p.setString(_kUser, jsonEncode(user.toJson()));
  }

  Future<User?> readUser() async {
    final raw = (await _p).getString(_kUser);
    if (raw == null) return null;
    return User.fromJson(jsonDecode(raw) as Map<String, dynamic>);
  }

  Future<void> clearSession() async {
    final p = await _p;
    await p.remove(_kToken);
    await p.remove(_kUser);
    await clearAttempt();
  }

  Future<String> readLocale() async => (await _p).getString(_kLocale) ?? 'uz';

  Future<void> writeLocale(String locale) async => (await _p).setString(_kLocale, locale);

  // --- Active paper ---

  /// Persist a freshly downloaded paper and mint the submission key for it.
  ///
  /// The key is generated exactly once, here — not at upload time — which is
  /// what makes an interrupted upload safe to retry.
  Future<void> writeAttempt(Attempt attempt) async {
    final p = await _p;
    await p.setString(_kAttempt, jsonEncode(attempt.toJson()));
    await p.setString(_kAnswers, jsonEncode(<String, int?>{}));
    await p.setString(_kSubmissionKey, _mintKey());
    await p.setString(_kStartedAt, DateTime.now().toUtc().toIso8601String());
    await p.setBool(_kPendingUpload, false);
  }

  Future<Attempt?> readAttempt() async {
    final raw = (await _p).getString(_kAttempt);
    if (raw == null) return null;
    return Attempt.fromJson(jsonDecode(raw) as Map<String, dynamic>);
  }

  Future<Map<int, int?>> readAnswers() async {
    final raw = (await _p).getString(_kAnswers);
    if (raw == null) return {};
    final decoded = jsonDecode(raw) as Map<String, dynamic>;
    return decoded.map((k, v) => MapEntry(int.parse(k), v as int?));
  }

  /// Write the whole answer map on every change.
  ///
  /// Rewriting the map rather than appending keeps it consistent if the app is
  /// killed mid-write, and at 30 questions the cost is irrelevant.
  Future<void> writeAnswers(Map<int, int?> answers) async {
    final encoded = answers.map((k, v) => MapEntry(k.toString(), v));
    await (await _p).setString(_kAnswers, jsonEncode(encoded));
  }

  Future<String> readSubmissionKey() async {
    final p = await _p;
    var key = p.getString(_kSubmissionKey);
    if (key == null) {
      key = _mintKey();
      await p.setString(_kSubmissionKey, key);
    }
    return key;
  }

  Future<int> readElapsedSeconds() async {
    final raw = (await _p).getString(_kStartedAt);
    if (raw == null) return 0;
    return DateTime.now().toUtc().difference(DateTime.parse(raw)).inSeconds;
  }

  /// Mark the paper as finished-but-not-yet-uploaded.
  ///
  /// This is the flag that distinguishes "still answering" from "answered,
  /// waiting for signal", so the app can retry on its own once connectivity
  /// returns instead of asking the student to do anything.
  Future<void> markPendingUpload() async => (await _p).setBool(_kPendingUpload, true);

  Future<bool> hasPendingUpload() async => (await _p).getBool(_kPendingUpload) ?? false;

  Future<void> clearAttempt() async {
    final p = await _p;
    await p.remove(_kAttempt);
    await p.remove(_kAnswers);
    await p.remove(_kSubmissionKey);
    await p.remove(_kStartedAt);
    await p.remove(_kPendingUpload);
  }

  static String _mintKey() {
    final rng = Random.secure();
    final bytes = List<int>.generate(16, (_) => rng.nextInt(256));
    return bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
  }
}
