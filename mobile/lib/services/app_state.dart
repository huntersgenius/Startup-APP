import 'dart:async';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';

import '../models/models.dart';
import 'api.dart';
import 'offline_store.dart';

/// Single source of truth for the client.
///
/// Deliberately one ChangeNotifier rather than a state-management framework:
/// the app has one screen flow and one background concern (getting a finished
/// paper uploaded), and a solo maintainer benefits more from one readable file
/// than from an architecture.
class AppState extends ChangeNotifier {
  AppState({required this.api, OfflineStore? store}) : store = store ?? OfflineStore();

  final ApiClient api;
  final OfflineStore store;

  User? user;
  List<ExamTemplate> exams = [];
  List<Pack> packs = [];
  List<AttemptSummary> history = [];

  Attempt? activeAttempt;
  Map<int, int?> answers = {};

  bool booting = true;
  bool online = true;
  bool uploading = false;
  String? lastError;

  StreamSubscription<List<ConnectivityResult>>? _connectivity;

  bool get signedIn => user != null;
  int get credits => user?.mockCredits ?? 0;

  Future<void> boot() async {
    api.locale = await store.readLocale();
    final token = await store.readToken();
    if (token != null) {
      api.token = token;
      user = await store.readUser();
      try {
        user = await api.me();
        await store.writeSession(token, user!);
      } on ApiException catch (e) {
        // A rejected token means the session is gone; a server hiccup does not.
        if (e.statusCode == 401) await signOut();
      } on OfflineException {
        // Keep the cached user and carry on: being offline is normal here.
      }
    }

    activeAttempt = await store.readAttempt();
    answers = await store.readAnswers();

    _watchConnectivity();
    booting = false;
    notifyListeners();

    if (signedIn) {
      unawaited(refresh());
      unawaited(flushPendingUpload());
    }
  }

  void _watchConnectivity() {
    _connectivity = Connectivity().onConnectivityChanged.listen((results) {
      final nowOnline = results.any((r) => r != ConnectivityResult.none);
      final regained = nowOnline && !online;
      online = nowOnline;
      notifyListeners();
      // The whole point of the pending-upload flag: recover without asking.
      if (regained) unawaited(flushPendingUpload());
    });
  }

  @override
  void dispose() {
    _connectivity?.cancel();
    super.dispose();
  }

  // --- Auth ---

  Future<String> requestOtp(String phone) => api.requestOtp(phone);

  Future<void> verifyOtp(String phone, String code, {String? displayName}) async {
    final (token, signedInUser) = await api.verifyOtp(phone, code, displayName: displayName);
    api.token = token;
    user = signedInUser;
    await store.writeSession(token, signedInUser);
    notifyListeners();
    await refresh();
  }

  Future<void> signOut() async {
    api.token = null;
    user = null;
    activeAttempt = null;
    answers = {};
    await store.clearSession();
    notifyListeners();
  }

  Future<void> setLocale(String locale) async {
    api.locale = locale;
    await store.writeLocale(locale);
    notifyListeners();
    await refresh();
  }

  // --- Data ---

  Future<void> refresh() async {
    try {
      final results = await Future.wait([api.exams(), api.packs(), api.history(), api.me()]);
      exams = results[0] as List<ExamTemplate>;
      packs = results[1] as List<Pack>;
      history = results[2] as List<AttemptSummary>;
      user = results[3] as User;
      lastError = null;
    } on OfflineException {
      // Cached catalog stays usable; no error surfaced for being offline.
    } on ApiException catch (e) {
      lastError = e.message;
    }
    notifyListeners();
  }

  // --- Exam loop ---

  /// Download a paper in full, then persist it before returning.
  ///
  /// Persisting first is what allows the student to lose signal immediately
  /// after starting and still complete the exam.
  Future<Attempt> startAttempt(int templateId) async {
    final attempt = await api.startAttempt(templateId);
    await store.writeAttempt(attempt);
    activeAttempt = attempt;
    answers = {};
    user = await _safeMe() ?? user;
    notifyListeners();
    return attempt;
  }

  Future<void> answerQuestion(int sortOrder, int? optionId) async {
    answers = {...answers, sortOrder: optionId};
    await store.writeAnswers(answers);
    notifyListeners();
  }

  /// Finish the paper and try to upload it.
  ///
  /// Returns null when the upload could not go out — the answers are already
  /// safe on disk and flagged for retry, so the caller shows "will send when
  /// you're back online" rather than an error.
  Future<AttemptResult?> submitActiveAttempt() async {
    final attempt = activeAttempt;
    if (attempt == null) return null;

    await store.markPendingUpload();
    uploading = true;
    notifyListeners();

    try {
      final result = await api.submitAttempt(
        attempt.id,
        submissionKey: await store.readSubmissionKey(),
        answers: _completeAnswerMap(attempt),
        elapsedSeconds: await store.readElapsedSeconds(),
      );
      await _finishAttempt();
      return result;
    } on OfflineException {
      return null;
    } on ApiException catch (e) {
      // A 409 means the server already has this paper — fetch the real result
      // rather than stranding the student on a retry loop.
      if (e.isConflict) {
        try {
          final result = await api.result(attempt.id);
          await _finishAttempt();
          return result;
        } on Exception {
          return null;
        }
      }
      lastError = e.message;
      return null;
    } finally {
      uploading = false;
      notifyListeners();
    }
  }

  /// Retry an upload left over from an offline submission.
  Future<AttemptResult?> flushPendingUpload() async {
    if (!await store.hasPendingUpload()) return null;
    if (activeAttempt == null) {
      await store.clearAttempt();
      return null;
    }
    return submitActiveAttempt();
  }

  /// Every question is sent, including untouched ones as explicit blanks, so
  /// the server grades the same paper the student saw.
  Map<int, int?> _completeAnswerMap(Attempt attempt) => {
        for (final item in attempt.items) item.sortOrder: answers[item.sortOrder],
      };

  Future<void> _finishAttempt() async {
    await store.clearAttempt();
    activeAttempt = null;
    answers = {};
    user = await _safeMe() ?? user;
    unawaited(refresh());
  }

  Future<User?> _safeMe() async {
    try {
      return await api.me();
    } on Exception {
      return null;
    }
  }

  // --- Billing ---

  Future<Map<String, dynamic>> checkout(int packId, String provider) =>
      api.checkout(packId, provider);

  Future<void> settleMock(int orderId) async {
    user = await api.settleMock(orderId);
    notifyListeners();
  }
}
