import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:tayyor/models/models.dart';
import 'package:tayyor/services/api.dart';

/// The client's job is to turn every kind of network failure into the two
/// cases the UI knows how to handle: OfflineException (retry later, work is
/// safe) and ApiException (the server said no). Anything leaking past those
/// two surfaces as a crash mid-exam.
void main() {
  ApiClient clientReturning(
    dynamic Function(http.Request request) handler, {
    int status = 200,
  }) {
    return ApiClient(
      baseUrl: 'http://test.local',
      httpClient: MockClient((request) async {
        final body = handler(request);
        return http.Response(
          body is String ? body : jsonEncode(body),
          status,
          headers: {'content-type': 'application/json; charset=utf-8'},
        );
      }),
    );
  }

  group('failure mapping', () {
    test('a dropped socket becomes OfflineException', () {
      final api = ApiClient(
        baseUrl: 'http://test.local',
        httpClient: MockClient((_) async => throw const SocketException('no route')),
      );
      expect(api.exams(), throwsA(isA<OfflineException>()));
    });

    test('a stalled request becomes OfflineException, not a crash', () {
      // The common regional-4G failure: the connection opens and then hangs.
      final api = ApiClient(
        baseUrl: 'http://test.local',
        httpClient: MockClient((_) async => throw TimeoutException('stalled')),
      );
      expect(api.exams(), throwsA(isA<OfflineException>()));
    });

    test('402 is surfaced as the paywall, not a generic error', () async {
      final api = clientReturning((_) => {'detail': 'no mock credits left'}, status: 402);
      try {
        await api.startAttempt(1);
        fail('expected ApiException');
      } on ApiException catch (e) {
        expect(e.isPaymentRequired, isTrue);
        expect(e.isConflict, isFalse);
        expect(e.message, 'no mock credits left');
      }
    });

    test('409 is surfaced as a conflict so submit can recover the result', () async {
      final api = clientReturning((_) => {'detail': 'attempt already submitted'}, status: 409);
      try {
        await api.result(7);
        fail('expected ApiException');
      } on ApiException catch (e) {
        expect(e.isConflict, isTrue);
      }
    });

    test('a structured detail object is unwrapped to its message', () async {
      final api = clientReturning(
        (_) => {
          'detail': {'message': 'an attempt is already in progress', 'attempt_id': 3}
        },
        status: 409,
      );
      try {
        await api.startAttempt(1);
        fail('expected ApiException');
      } on ApiException catch (e) {
        expect(e.message, 'an attempt is already in progress');
      }
    });

    test('a non-JSON error body does not itself throw', () async {
      final api = clientReturning((_) => '<html>502 Bad Gateway</html>', status: 502);
      try {
        await api.exams();
        fail('expected ApiException');
      } on ApiException catch (e) {
        expect(e.statusCode, 502);
      }
    });
  });

  group('headers', () {
    test('the bearer token and locale travel on every request', () async {
      late http.Request seen;
      final api = ApiClient(
        baseUrl: 'http://test.local',
        httpClient: MockClient((request) async {
          seen = request;
          return http.Response('[]', 200);
        }),
      );
      api.token = 'token-123';
      api.locale = 'ru';
      await api.exams();

      expect(seen.headers['Authorization'], 'Bearer token-123');
      expect(seen.headers['Accept-Language'], 'ru');
    });

    test('no Authorization header before sign-in', () async {
      late http.Request seen;
      final api = ApiClient(
        baseUrl: 'http://test.local',
        httpClient: MockClient((request) async {
          seen = request;
          return http.Response('[]', 200);
        }),
      );
      await api.exams();
      expect(seen.headers.containsKey('Authorization'), isFalse);
    });
  });

  group('submission', () {
    test('unanswered questions are sent as explicit nulls', () async {
      late Map<String, dynamic> sent;
      final api = ApiClient(
        baseUrl: 'http://test.local',
        httpClient: MockClient((request) async {
          sent = jsonDecode(request.body) as Map<String, dynamic>;
          // The charset matters: http.Response falls back to Latin-1, which
          // cannot encode the Uzbek and Russian text every response carries.
          return http.Response(
            jsonEncode(_resultFixture),
            200,
            headers: {'content-type': 'application/json; charset=utf-8'},
          );
        }),
      );

      await api.submitAttempt(
        5,
        submissionKey: 'key-0000000000',
        answers: {1: 42, 2: null, 3: 7},
        elapsedSeconds: 900,
      );

      final answers = sent['answers'] as List<dynamic>;
      expect(answers, hasLength(3));
      // A blank must be transmitted, not omitted — otherwise the server would
      // grade a different paper than the student saw.
      expect(answers[1], {'sort_order': 2, 'selected_option_id': null});
      expect(sent['submission_key'], 'key-0000000000');
      expect(sent['client_elapsed_seconds'], 900);
    });

    test('Uzbek and Russian text decodes as UTF-8, not mangled', () async {
      // Every string this app renders is Uzbek Latin (with ʻ, gʻ, oʻ) or
      // Cyrillic. Decoding via bodyBytes rather than .body is what keeps them
      // intact.
      final api = clientReturning((_) => {
            'id': 1,
            'phone': '+998901112233',
            'display_name': 'Aziz Gʻofurov',
            'locale': 'ru',
            'mock_credits': 3,
          });
      final user = await api.me();
      expect(user.displayName, 'Aziz Gʻofurov');
      expect(user.displayName, contains('ʻ'));
    });

    test('a result parses into a verdict the UI can colour', () async {
      final api = clientReturning((_) => _resultFixture);
      final result = await api.result(5);
      expect(result.verdict, Verdict.borderline);
      expect(result.rawPoints, 23.1);
      expect(result.weakestTopics.single.name, 'Mustaqillik davri');
    });
  });
}

const _resultFixture = {
  'attempt_id': 5,
  'template_title': 'DTM — majburiy blok',
  'status': 'submitted',
  'submitted_at': '2026-08-20T10:00:00Z',
  'raw_points': 23.1,
  'max_points': 33.0,
  'percent': 70.0,
  'pass_points': 23.1,
  'correct_count': 21,
  'question_count': 30,
  'answered_count': 30,
  'predicted_points': 23.1,
  'verdict': 'borderline',
  'verdict_message': 'Chegaradasiz.',
  'by_subject': <Map<String, dynamic>>[],
  'by_topic': <Map<String, dynamic>>[],
  'weakest_topics': [
    {
      'key': 'tarix.mustaqillik',
      'name': 'Mustaqillik davri',
      'total': 4,
      'correct': 0,
      'points_earned': 0.0,
      'points_possible': 4.4,
      'percent': 0.0,
    }
  ],
  'review': <Map<String, dynamic>>[],
};
