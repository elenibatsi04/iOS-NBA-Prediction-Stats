import SwiftUI

struct GameDetailView: View {
    let game: Game
    @State private var search = ""
    @State private var sortStat: Stat? = nil     // nil = sort by name

    private func visible(_ team: String) -> [Player] {
        let all = game.players(for: team)
        let filtered = search.isEmpty ? all : all.filter { $0.name.localizedCaseInsensitiveContains(search) }
        if let stat = sortStat {
            return filtered.sorted { $0.median(stat) > $1.median(stat) }
        }
        return filtered.sorted { $0.name < $1.name }
    }

    var body: some View {
        List {
            ForEach([game.away, game.home], id: \.self) { team in
                let players = visible(team)
                if !players.isEmpty {
                    Section(team) {
                        ForEach(players) { player in
                            NavigationLink(value: player) {
                                PlayerRow(player: player, highlight: sortStat)
                            }
                        }
                    }
                }
            }
        }
        .listStyle(.plain)
        .navigationTitle(game.title)
        .navigationBarTitleDisplayMode(.inline)
        .navigationDestination(for: Player.self) { PlayerDetailView(player: $0) }
        .searchable(text: $search, prompt: "Search players")
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Menu {
                    Button("Name") { sortStat = nil }
                    Divider()
                    ForEach(Stat.allCases) { stat in
                        Button("Projected \(stat.title)") { sortStat = stat }
                    }
                } label: {
                    Label("Sort", systemImage: "arrow.up.arrow.down")
                }
            }
        }
    }
}
