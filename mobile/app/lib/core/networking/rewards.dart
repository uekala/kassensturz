/// Etwas Verdientes: Monatsmedaille, Abzeichen, Sparziel oder Challenge.
class Reward {
  const Reward({
    required this.key,
    required this.kind,
    required this.title,
    this.detail = '',
    this.level,
  });

  factory Reward.fromJson(Map<String, dynamic> json) => Reward(
    key: json['key']?.toString() ?? '',
    kind: json['kind']?.toString() ?? '',
    title: json['title']?.toString() ?? '',
    detail: json['detail']?.toString() ?? '',
    level: json['level'] is String ? json['level'] as String : null,
  );

  final String key;

  /// goal, month, badge oder challenge.
  final String kind;
  final String title;
  final String detail;

  /// Bei einer Monatsmedaille gold, silver oder bronze.
  final String? level;
}

/// Ein Abzeichen, verdient oder noch offen.
class RewardBadge {
  const RewardBadge({
    required this.title,
    required this.hint,
    required this.earned,
  });

  factory RewardBadge.fromJson(Map<String, dynamic> json) => RewardBadge(
    title: json['title']?.toString() ?? '',
    hint: json['hint']?.toString() ?? '',
    earned: json['earned_on'] is String,
  );

  final String title;

  /// Wofür es das Abzeichen gibt.
  final String hint;
  final bool earned;
}

/// Die laufende Wochen-Challenge.
class RewardChallenge {
  const RewardChallenge({
    required this.category,
    required this.limitCents,
    required this.spentCents,
    required this.daysLeft,
    required this.resultOn,
  });

  factory RewardChallenge.fromJson(Map<String, dynamic> json) =>
      RewardChallenge(
        category: json['category']?.toString() ?? '',
        limitCents: _int(json['limit_cents']),
        spentCents: _int(json['spent_cents']),
        daysLeft: _int(json['days_left']),
        resultOn: json['result_on']?.toString() ?? '',
      );

  final String category;
  final int limitCents;
  final int spentCents;

  /// Tage mit heute; 0, wenn die Woche um ist und das Ergebnis noch aussteht.
  final int daysLeft;
  final String resultOn;

  bool get over => spentCents > limitCents;
}

/// Ein Vorschlag für eine Challenge, aus den Ausgaben der letzten Wochen.
class ChallengeSuggestion {
  const ChallengeSuggestion({
    required this.categoryId,
    required this.category,
    required this.usualCents,
    required this.limitCents,
  });

  factory ChallengeSuggestion.fromJson(Map<String, dynamic> json) =>
      ChallengeSuggestion(
        categoryId: _int(json['category_id']),
        category: json['category']?.toString() ?? '',
        usualCents: _int(json['usual_cents']),
        limitCents: _int(json['limit_cents']),
      );

  final int categoryId;
  final String category;
  final int usualCents;
  final int limitCents;
}

/// Alles zu den Erfolgen dieser Person (Kassensturz 0.3.181).
class ServerRewards {
  const ServerRewards({
    required this.enabled,
    this.fresh = const [],
    this.months = const [],
    this.badges = const [],
    this.suggestions = const [],
    this.challenge,
  });

  factory ServerRewards.fromJson(Map<String, dynamic> json) => ServerRewards(
    enabled: json['enabled'] == true,
    fresh: _list(json['new'], Reward.fromJson),
    months: _list(json['months'], Reward.fromJson),
    badges: _list(json['badges'], RewardBadge.fromJson),
    suggestions: _list(json['suggestions'], ChallengeSuggestion.fromJson),
    challenge: json['challenge'] is Map
        ? RewardChallenge.fromJson(
            Map<String, dynamic>.from(json['challenge'] as Map),
          )
        : null,
  );

  final bool enabled;

  /// Noch nicht gefeiert.
  final List<Reward> fresh;
  final List<Reward> months;
  final List<RewardBadge> badges;
  final List<ChallengeSuggestion> suggestions;
  final RewardChallenge? challenge;

  int get earned => badges.where((badge) => badge.earned).length;

  ServerRewards celebrated() => ServerRewards(
    enabled: enabled,
    months: months,
    badges: badges,
    suggestions: suggestions,
    challenge: challenge,
  );
}

int _int(Object? value) => value is int ? value : 0;

List<T> _list<T>(Object? raw, T Function(Map<String, dynamic>) read) => [
  if (raw is List)
    for (final item in raw.whereType<Map>())
      read(Map<String, dynamic>.from(item)),
];
