import SwiftUI

@main
struct NBAStatPredictorApp: App {
    @State private var store = PredictionStore()

    var body: some Scene {
        WindowGroup {
            GameListView()
                .environment(store)
                .task { await store.refresh() }
        }
    }
}
