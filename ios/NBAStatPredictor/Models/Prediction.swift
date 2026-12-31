import Foundation

/// The stats the model predicts. Raw values match the keys in predictions.json.
enum Stat: String, CaseIterable, Identifiable {
    case pts = "PTS"
    case reb = "REB"
    case ast = "AST"
    case fg3m = "FG3M"
    case tov = "TOV"
    case stl = "STL"
    case blk = "BLK"

    var id: String { rawValue }

    var title: String {
        switch self {
        case .pts: return "Points"
        case .reb: return "Rebounds"
        case .ast: return "Assists"
        case .fg3m: return "3-Pointers Made"
        case .tov: return "Turnovers"
        case .stl: return "Steals"
        case .blk: return "Blocks"
        }
    }

    var short: String {
        switch self {
        case .fg3m: return "3PM"
        default: return rawValue
        }
    }
}

/// Predicted quantiles for one stat. p10...p90 is the 80% interval.
struct QuantileSet: Codable, Hashable {
    let p10: Double
    let p25: Double
    let p50: Double
    let p75: Double
    let p90: Double
}

private enum DateParsing {
    static let yyyyMMdd: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withFullDate]
        return f
    }()

    static func format(_ raw: String, style: Date.FormatStyle) -> String {
        guard let date = yyyyMMdd.date(from: raw) else { return raw }
        return date.formatted(style)
    }
}

struct GameLine: Codable, Identifiable, Hashable {
    let date: String          // "2026-11-18"
    let opp: String?
    let home: Bool
    let wl: String?
    let min: Double?
    let stats: [String: Double]

    var id: String { date + (opp ?? "") }

    func value(_ stat: Stat) -> Double? { stats[stat.rawValue] }

    var opponentLabel: String {
        guard let opp else { return "—" }
        return home ? "vs \(opp)" : "@ \(opp)"
    }

    var shortDate: String {
        DateParsing.format(date, style: .dateTime.month(.abbreviated).day())
    }
}

/// The team's next scheduled game.
struct NextGame: Codable, Hashable {
    let date: String          // "2026-12-04"
    let opp: String
    let home: Bool
    let venue: String?

    var shortDate: String {
        DateParsing.format(date, style: .dateTime.weekday(.abbreviated).day().month(.abbreviated))
    }

    var label: String { "\(home ? "vs" : "@") \(opp) · \(shortDate)" }
}

struct Player: Codable, Identifiable, Hashable {
    let id: Int
    let name: String
    let team: String
    let injuryStatus: String?
    let nextGame: NextGame?
    let projection: [String: QuantileSet]
    let recent: [GameLine]          // most recent first

    func quantiles(_ stat: Stat) -> QuantileSet? { projection[stat.rawValue] }
    func median(_ stat: Stat) -> Double { projection[stat.rawValue]?.p50 ?? 0 }

    func recentAverage(_ stat: Stat) -> Double? {
        let values = recent.compactMap { $0.value(stat) }
        guard !values.isEmpty else { return nil }
        return values.reduce(0, +) / Double(values.count)
    }

    var recentMinutesAverage: Double? {
        let mins = recent.compactMap(\.min)
        guard !mins.isEmpty else { return nil }
        return mins.reduce(0, +) / Double(mins.count)
    }
}

struct PredictionFile: Codable {
    let generatedAt: Date
    let asOf: String
    let trainedThrough: String?
    let dataThrough: String?
    let assumptions: String?
    let stats: [String]
    let players: [Player]
}

/// One scheduled game, built from the players' next_game entries.
struct Game: Identifiable, Hashable {
    let id: String
    let date: String
    let home: String
    let away: String
    let venue: String?
    let players: [Player]

    static func == (lhs: Game, rhs: Game) -> Bool { lhs.id == rhs.id }
    func hash(into hasher: inout Hasher) { hasher.combine(id) }

    var title: String { "\(away) @ \(home)" }

    var shortDate: String {
        DateParsing.format(date, style: .dateTime.weekday(.abbreviated).day().month(.abbreviated))
    }

    func players(for team: String) -> [Player] {
        players.filter { $0.team == team }
    }
}

extension PredictionFile {
    /// Games in date order, each with the players projected for it.
    var games: [Game] {
        func teams(_ player: Player, _ next: NextGame) -> (home: String, away: String) {
            next.home ? (player.team, next.opp) : (next.opp, player.team)
        }
        var grouped: [String: [Player]] = [:]
        for player in players {
            guard let next = player.nextGame else { continue }
            let t = teams(player, next)
            grouped["\(next.date)|\(t.home)|\(t.away)", default: []].append(player)
        }
        var result: [Game] = []
        for (key, group) in grouped {
            guard let next = group[0].nextGame else { continue }
            let t = teams(group[0], next)
            result.append(Game(id: key, date: next.date, home: t.home, away: t.away,
                               venue: next.venue, players: group))
        }
        return result.sorted { ($0.date, $0.id) < ($1.date, $1.id) }
    }
}

func formatStat(_ value: Double) -> String {
    String(format: "%.1f", value)
}
