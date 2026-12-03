import SwiftUI

struct PlayerRow: View {
    let player: Player
    let highlight: Stat?

    var body: some View {
        HStack {
            Text(player.name).font(.headline)
            Spacer()
            HStack(spacing: 10) {
                ForEach([Stat.pts, .reb, .ast], id: \.self) { stat in
                    VStack(spacing: 0) {
                        Text(formatStat(player.median(stat)))
                            .font(.subheadline.monospacedDigit().weight(stat == highlight ? .bold : .regular))
                        Text(stat.short).font(.caption2).foregroundStyle(.secondary)
                    }
                }
            }
        }
    }
}
