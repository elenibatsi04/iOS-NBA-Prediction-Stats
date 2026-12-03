import SwiftUI

struct GameListView: View {
    @Environment(PredictionStore.self) private var store
    @State private var showSettings = false

    private var days: [(key: String, value: [Game])] {
        let all = store.file?.games ?? []
        return Dictionary(grouping: all, by: { $0.date })
            .sorted { $0.key < $1.key }
    }

    var body: some View {
        NavigationStack {
            Group {
                if store.file == nil {
                    ContentUnavailableView(
                        "No projections yet",
                        systemImage: "sportscourt",
                        description: Text("Run `python -m src.export` and rebuild the app, or set an update URL in Settings.")
                    )
                } else if days.isEmpty {
                    ContentUnavailableView(
                        "No upcoming games",
                        systemImage: "calendar",
                        description: Text("There are no games to project right now. Pull down to refresh.")
                    )
                } else {
                    List {
                        ForEach(days, id: \.key) { day in
                            Section(day.value[0].shortDate) {
                                ForEach(day.value) { game in
                                    NavigationLink(value: game) { GameRow(game: game) }
                                }
                            }
                        }
                    }
                }
            }
            .navigationTitle("NBA")
            .navigationDestination(for: Game.self) { GameDetailView(game: $0) }
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showSettings = true } label: {
                        Label("Settings", systemImage: "gearshape")
                    }
                }
            }
            .sheet(isPresented: $showSettings) {
                SettingsView().environment(store)
            }
            .refreshable { await store.refresh() }
            .overlay(alignment: .top) {
                if store.isRefreshing { ProgressView().padding(.top, 8) }
            }
        }
    }
}

private struct GameRow: View {
    let game: Game

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(game.title).font(.headline)
            if let venue = game.venue {
                Text(venue)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }
}
