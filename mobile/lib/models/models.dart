/// Wire models. Every one round-trips through JSON because the exam paper and
/// any pending submission are cached on disk for offline use.
library;

class User {
  final int id;
  final String phone;
  final String? displayName;
  final String locale;
  final int mockCredits;

  const User({
    required this.id,
    required this.phone,
    this.displayName,
    required this.locale,
    required this.mockCredits,
  });

  factory User.fromJson(Map<String, dynamic> j) => User(
        id: j['id'] as int,
        phone: j['phone'] as String,
        displayName: j['display_name'] as String?,
        locale: j['locale'] as String? ?? 'uz',
        mockCredits: j['mock_credits'] as int? ?? 0,
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'phone': phone,
        'display_name': displayName,
        'locale': locale,
        'mock_credits': mockCredits,
      };
}

class Subject {
  final int id;
  final String code;
  final String name;

  const Subject({required this.id, required this.code, required this.name});

  factory Subject.fromJson(Map<String, dynamic> j) =>
      Subject(id: j['id'] as int, code: j['code'] as String, name: j['name'] as String);
}

class ExamBlock {
  final Subject subject;
  final int questionCount;
  final double pointsPerQuestion;

  const ExamBlock({
    required this.subject,
    required this.questionCount,
    required this.pointsPerQuestion,
  });

  factory ExamBlock.fromJson(Map<String, dynamic> j) => ExamBlock(
        subject: Subject.fromJson(j['subject'] as Map<String, dynamic>),
        questionCount: j['question_count'] as int,
        pointsPerQuestion: (j['points_per_question'] as num).toDouble(),
      );
}

class ExamTemplate {
  final int id;
  final String code;
  final String kind;
  final String title;
  final int durationSeconds;
  final int questionCount;
  final double maxPoints;
  final double passPoints;
  final List<ExamBlock> blocks;

  const ExamTemplate({
    required this.id,
    required this.code,
    required this.kind,
    required this.title,
    required this.durationSeconds,
    required this.questionCount,
    required this.maxPoints,
    required this.passPoints,
    required this.blocks,
  });

  factory ExamTemplate.fromJson(Map<String, dynamic> j) => ExamTemplate(
        id: j['id'] as int,
        code: j['code'] as String,
        kind: j['kind'] as String,
        title: j['title'] as String,
        durationSeconds: j['duration_seconds'] as int,
        questionCount: j['question_count'] as int,
        maxPoints: (j['max_points'] as num).toDouble(),
        passPoints: (j['pass_points'] as num).toDouble(),
        blocks: (j['blocks'] as List<dynamic>)
            .map((b) => ExamBlock.fromJson(b as Map<String, dynamic>))
            .toList(),
      );
}

class AnswerOption {
  final int id;
  final String label;
  final String text;

  const AnswerOption({required this.id, required this.label, required this.text});

  factory AnswerOption.fromJson(Map<String, dynamic> j) =>
      AnswerOption(id: j['id'] as int, label: j['label'] as String, text: j['text'] as String);

  Map<String, dynamic> toJson() => {'id': id, 'label': label, 'text': text};
}

class AttemptItem {
  final int sortOrder;
  final int questionId;
  final String subjectCode;
  final String topicName;
  final double points;
  final String stem;
  final List<AnswerOption> options;

  const AttemptItem({
    required this.sortOrder,
    required this.questionId,
    required this.subjectCode,
    required this.topicName,
    required this.points,
    required this.stem,
    required this.options,
  });

  factory AttemptItem.fromJson(Map<String, dynamic> j) => AttemptItem(
        sortOrder: j['sort_order'] as int,
        questionId: j['question_id'] as int,
        subjectCode: j['subject_code'] as String,
        topicName: j['topic_name'] as String,
        points: (j['points'] as num).toDouble(),
        stem: j['stem'] as String,
        options: (j['options'] as List<dynamic>)
            .map((o) => AnswerOption.fromJson(o as Map<String, dynamic>))
            .toList(),
      );

  Map<String, dynamic> toJson() => {
        'sort_order': sortOrder,
        'question_id': questionId,
        'subject_code': subjectCode,
        'topic_name': topicName,
        'points': points,
        'stem': stem,
        'options': options.map((o) => o.toJson()).toList(),
      };
}

class Attempt {
  final int id;
  final int templateId;
  final String templateTitle;
  final String status;
  final DateTime startedAt;
  final DateTime deadlineAt;
  final double maxPoints;
  final double passPoints;
  final List<AttemptItem> items;

  const Attempt({
    required this.id,
    required this.templateId,
    required this.templateTitle,
    required this.status,
    required this.startedAt,
    required this.deadlineAt,
    required this.maxPoints,
    required this.passPoints,
    required this.items,
  });

  factory Attempt.fromJson(Map<String, dynamic> j) => Attempt(
        id: j['id'] as int,
        templateId: j['template_id'] as int,
        templateTitle: j['template_title'] as String,
        status: j['status'] as String,
        startedAt: DateTime.parse(j['started_at'] as String).toLocal(),
        deadlineAt: DateTime.parse(j['deadline_at'] as String).toLocal(),
        maxPoints: (j['max_points'] as num).toDouble(),
        passPoints: (j['pass_points'] as num).toDouble(),
        items: (j['items'] as List<dynamic>)
            .map((i) => AttemptItem.fromJson(i as Map<String, dynamic>))
            .toList(),
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'template_id': templateId,
        'template_title': templateTitle,
        'status': status,
        'started_at': startedAt.toUtc().toIso8601String(),
        'deadline_at': deadlineAt.toUtc().toIso8601String(),
        'max_points': maxPoints,
        'pass_points': passPoints,
        'items': items.map((i) => i.toJson()).toList(),
      };
}

class Breakdown {
  final String key;
  final String name;
  final int total;
  final int correct;
  final double pointsEarned;
  final double pointsPossible;
  final double percent;

  const Breakdown({
    required this.key,
    required this.name,
    required this.total,
    required this.correct,
    required this.pointsEarned,
    required this.pointsPossible,
    required this.percent,
  });

  factory Breakdown.fromJson(Map<String, dynamic> j) => Breakdown(
        key: j['key'] as String,
        name: j['name'] as String,
        total: j['total'] as int,
        correct: j['correct'] as int,
        pointsEarned: (j['points_earned'] as num).toDouble(),
        pointsPossible: (j['points_possible'] as num).toDouble(),
        percent: (j['percent'] as num).toDouble(),
      );
}

class ReviewItem {
  final int sortOrder;
  final String stem;
  final String topicName;
  final int? selectedOptionId;
  final int correctOptionId;
  final bool isCorrect;
  final String? explanation;
  final List<AnswerOption> options;

  const ReviewItem({
    required this.sortOrder,
    required this.stem,
    required this.topicName,
    this.selectedOptionId,
    required this.correctOptionId,
    required this.isCorrect,
    this.explanation,
    required this.options,
  });

  factory ReviewItem.fromJson(Map<String, dynamic> j) => ReviewItem(
        sortOrder: j['sort_order'] as int,
        stem: j['stem'] as String,
        topicName: j['topic_name'] as String,
        selectedOptionId: j['selected_option_id'] as int?,
        correctOptionId: j['correct_option_id'] as int,
        isCorrect: j['is_correct'] as bool,
        explanation: j['explanation'] as String?,
        options: (j['options'] as List<dynamic>)
            .map((o) => AnswerOption.fromJson(o as Map<String, dynamic>))
            .toList(),
      );
}

enum Verdict { ready, borderline, notReady }

Verdict verdictFromString(String raw) => switch (raw) {
      'ready' => Verdict.ready,
      'borderline' => Verdict.borderline,
      _ => Verdict.notReady,
    };

class AttemptResult {
  final int attemptId;
  final String templateTitle;
  final String status;
  final double rawPoints;
  final double maxPoints;
  final double percent;
  final double passPoints;
  final int correctCount;
  final int questionCount;
  final int answeredCount;
  final double predictedPoints;
  final Verdict verdict;
  final String verdictMessage;
  final List<Breakdown> bySubject;
  final List<Breakdown> byTopic;
  final List<Breakdown> weakestTopics;
  final List<ReviewItem> review;

  const AttemptResult({
    required this.attemptId,
    required this.templateTitle,
    required this.status,
    required this.rawPoints,
    required this.maxPoints,
    required this.percent,
    required this.passPoints,
    required this.correctCount,
    required this.questionCount,
    required this.answeredCount,
    required this.predictedPoints,
    required this.verdict,
    required this.verdictMessage,
    required this.bySubject,
    required this.byTopic,
    required this.weakestTopics,
    required this.review,
  });

  factory AttemptResult.fromJson(Map<String, dynamic> j) {
    List<Breakdown> rows(String key) => ((j[key] ?? []) as List<dynamic>)
        .map((r) => Breakdown.fromJson(r as Map<String, dynamic>))
        .toList();
    return AttemptResult(
      attemptId: j['attempt_id'] as int,
      templateTitle: j['template_title'] as String,
      status: j['status'] as String,
      rawPoints: (j['raw_points'] as num).toDouble(),
      maxPoints: (j['max_points'] as num).toDouble(),
      percent: (j['percent'] as num).toDouble(),
      passPoints: (j['pass_points'] as num).toDouble(),
      correctCount: j['correct_count'] as int,
      questionCount: j['question_count'] as int,
      answeredCount: j['answered_count'] as int,
      predictedPoints: (j['predicted_points'] as num).toDouble(),
      verdict: verdictFromString(j['verdict'] as String),
      verdictMessage: j['verdict_message'] as String,
      bySubject: rows('by_subject'),
      byTopic: rows('by_topic'),
      weakestTopics: rows('weakest_topics'),
      review: ((j['review'] ?? []) as List<dynamic>)
          .map((r) => ReviewItem.fromJson(r as Map<String, dynamic>))
          .toList(),
    );
  }
}

class AttemptSummary {
  final int id;
  final String templateTitle;
  final String status;
  final DateTime startedAt;
  final double? rawPoints;
  final double maxPoints;
  final double? percent;
  final String? verdict;

  const AttemptSummary({
    required this.id,
    required this.templateTitle,
    required this.status,
    required this.startedAt,
    this.rawPoints,
    required this.maxPoints,
    this.percent,
    this.verdict,
  });

  factory AttemptSummary.fromJson(Map<String, dynamic> j) => AttemptSummary(
        id: j['id'] as int,
        templateTitle: j['template_title'] as String,
        status: j['status'] as String,
        startedAt: DateTime.parse(j['started_at'] as String).toLocal(),
        rawPoints: (j['raw_points'] as num?)?.toDouble(),
        maxPoints: (j['max_points'] as num).toDouble(),
        percent: (j['percent'] as num?)?.toDouble(),
        verdict: j['verdict'] as String?,
      );
}

class Pack {
  final int id;
  final String code;
  final String title;
  final int mockCredits;
  final int priceUzs;
  final int pricePerMockUzs;

  const Pack({
    required this.id,
    required this.code,
    required this.title,
    required this.mockCredits,
    required this.priceUzs,
    required this.pricePerMockUzs,
  });

  factory Pack.fromJson(Map<String, dynamic> j) => Pack(
        id: j['id'] as int,
        code: j['code'] as String,
        title: j['title'] as String,
        mockCredits: j['mock_credits'] as int,
        priceUzs: j['price_uzs'] as int,
        pricePerMockUzs: j['price_per_mock_uzs'] as int,
      );
}
