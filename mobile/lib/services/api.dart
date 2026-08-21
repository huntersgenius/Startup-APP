import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../models/models.dart';

class ApiException implements Exception {
  final int statusCode;
  final String message;

  ApiException(this.statusCode, this.message);

  /// The paywall. Surfaced as its own case because the UI reacts to it with a
  /// pack sheet rather than an error.
  bool get isPaymentRequired => statusCode == 402;

  bool get isConflict => statusCode == 409;

  @override
  String toString() => 'ApiException($statusCode): $message';
}

class OfflineException implements Exception {
  @override
  String toString() => 'OfflineException';
}

class ApiClient {
  ApiClient({required this.baseUrl, http.Client? httpClient})
      : _http = httpClient ?? http.Client();

  /// Long enough for a slow regional connection to finish, short enough that a
  /// dead link surfaces before the student gives up on the screen.
  static const _requestTimeout = Duration(seconds: 25);

  final String baseUrl;
  final http.Client _http;

  String? token;
  String locale = 'uz';

  Map<String, String> get _headers => {
        'Accept-Language': locale,
        if (token != null) 'Authorization': 'Bearer $token',
      };

  Future<dynamic> _send(
    String method,
    String path, {
    Map<String, dynamic>? body,
    Map<String, String>? query,
  }) async {
    final uri = Uri.parse('$baseUrl$path').replace(queryParameters: query);
    final headers = {..._headers, if (body != null) 'Content-Type': 'application/json'};

    final http.Response response;
    try {
      final payload = body == null ? null : jsonEncode(body);
      final pending = switch (method) {
        'GET' => _http.get(uri, headers: headers),
        'POST' => _http.post(uri, headers: headers, body: payload),
        'PATCH' => _http.patch(uri, headers: headers, body: payload),
        _ => throw ArgumentError('unsupported method $method'),
      };
      response = await pending.timeout(_requestTimeout);
    } on SocketException {
      throw OfflineException();
    } on HttpException {
      throw OfflineException();
    } on TimeoutException {
      // A stalled request is the common failure on weak regional 4G — far more
      // common than a clean socket error. It has to land on the same offline
      // path, or a hung upload surfaces as a crash instead of "saved, will
      // send when you're back online".
      throw OfflineException();
    }

    if (response.statusCode >= 400) {
      throw ApiException(response.statusCode, _extractDetail(response.body));
    }
    if (response.body.isEmpty) return null;
    return jsonDecode(utf8.decode(response.bodyBytes));
  }

  String _extractDetail(String body) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map && decoded['detail'] != null) {
        final detail = decoded['detail'];
        if (detail is String) return detail;
        if (detail is Map && detail['message'] != null) return detail['message'].toString();
        return jsonEncode(detail);
      }
    } catch (_) {
      // Fall through to the raw body.
    }
    return body.isEmpty ? 'request failed' : body;
  }

  // --- Auth ---

  Future<String> requestOtp(String phone) async {
    final body = await _send('POST', '/auth/request-otp', body: {'phone': phone});
    // Only populated outside production; lets the dev build skip the SMS.
    return (body as Map<String, dynamic>)['debug_code'] as String? ?? '';
  }

  Future<(String, User)> verifyOtp(String phone, String code, {String? displayName}) async {
    final body = await _send('POST', '/auth/verify-otp', body: {
      'phone': phone,
      'code': code,
      if (displayName != null) 'display_name': displayName,
      'locale': locale,
    }) as Map<String, dynamic>;
    return (body['access_token'] as String, User.fromJson(body['user'] as Map<String, dynamic>));
  }

  Future<User> me() async =>
      User.fromJson(await _send('GET', '/auth/me') as Map<String, dynamic>);

  // --- Catalog ---

  Future<List<ExamTemplate>> exams() async {
    final rows = await _send('GET', '/exams') as List<dynamic>;
    return rows.map((r) => ExamTemplate.fromJson(r as Map<String, dynamic>)).toList();
  }

  // --- Attempts ---

  Future<Attempt> startAttempt(int templateId) async => Attempt.fromJson(
      await _send('POST', '/attempts', body: {'template_id': templateId})
          as Map<String, dynamic>);

  Future<Attempt> fetchAttempt(int attemptId) async =>
      Attempt.fromJson(await _send('GET', '/attempts/$attemptId') as Map<String, dynamic>);

  Future<AttemptResult> submitAttempt(
    int attemptId, {
    required String submissionKey,
    required Map<int, int?> answers,
    int? elapsedSeconds,
  }) async {
    final body = await _send('POST', '/attempts/$attemptId/submit', body: {
      'submission_key': submissionKey,
      'client_elapsed_seconds': elapsedSeconds,
      'answers': answers.entries
          .map((e) => {'sort_order': e.key, 'selected_option_id': e.value})
          .toList(),
    });
    return AttemptResult.fromJson(body as Map<String, dynamic>);
  }

  Future<AttemptResult> result(int attemptId) async => AttemptResult.fromJson(
      await _send('GET', '/attempts/$attemptId/result') as Map<String, dynamic>);

  Future<List<AttemptSummary>> history() async {
    final rows = await _send('GET', '/attempts') as List<dynamic>;
    return rows.map((r) => AttemptSummary.fromJson(r as Map<String, dynamic>)).toList();
  }

  // --- Billing ---

  Future<List<Pack>> packs() async {
    final rows = await _send('GET', '/packs') as List<dynamic>;
    return rows.map((r) => Pack.fromJson(r as Map<String, dynamic>)).toList();
  }

  Future<Map<String, dynamic>> checkout(int packId, String provider) async =>
      await _send('POST', '/checkout', body: {'pack_id': packId, 'provider': provider})
          as Map<String, dynamic>;

  Future<User> settleMock(int orderId) async =>
      User.fromJson(await _send('POST', '/checkout/$orderId/settle-mock') as Map<String, dynamic>);
}
