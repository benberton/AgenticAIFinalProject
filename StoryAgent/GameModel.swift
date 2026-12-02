import SwiftUI
import Observation

/// Where the visitor is in the case. Each step is one screen.
enum Step: Equatable {
    /// The story server is writing; the text says what for.
    case loading(String)
    /// The case: the client, the question, how it works.
    case briefing
    /// Follow the clue and the map to the next object.
    case find(Clue)
    /// At the object: look, collect the evidence, pick the next lead.
    case atObject(Visit)
    /// The story server couldn't be reached.
    case failed(String)
}

/// One object the visitor found, and the evidence they collected there.
struct CaseNote: Identifiable, Hashable {
    var id: String { object.id }
    let object: MuseumObject
    let evidence: [Evidence]
}

@MainActor
@Observable
final class GameModel {
    enum Screen: Equatable { case welcome, setup, story, end }

    var screen: Screen = .welcome
    var prefs = Preferences()

    private(set) var step: Step = .loading("")
    private(set) var theCase: Case?
    private(set) var notes: [CaseNote] = []
    private(set) var ending: Ending?

    /// At the object: has the visitor made their guess (or skipped it)? Then the evidence shows.
    private(set) var evidenceUnlocked = false
    private(set) var guessed: Int?

    /// The floor plan, and where the visitor is in it.
    private(set) var exhibition: ExhibitionPlan?
    private(set) var activeClue: Clue?
    private var firstClue: Clue?
    private var currentRoom: Int?
    /// Rooms the visitor found an object in, for the floor plan.
    private(set) var visitedRooms: Set<Int> = []

    var rating = 0
    private var retry: (() -> Void)?

    /// The case ends after this many objects, based on the time the visitor has.
    var targetCount: Int { prefs.visitLength.objectCount }
    var foundCount: Int { notes.count }

    private let engine: StoryEngine = RietbergStoryEngine()

    // MARK: Navigation

    func goToSetup() { screen = .setup }

    func backToWelcome() {
        resetStory()
        prefs = Preferences()
        screen = .welcome
    }

    func beginStory() {
        resetStory()
        screen = .story
        run("Writing your case", again: beginStory) { [self] in
            let opening = try await engine.opening(for: prefs)
            theCase = opening.theCase
            exhibition = opening.exhibition
            firstClue = opening.firstClue
            step = .briefing
        }
    }

    // MARK: The case

    func startSearch() {
        guard let clue = firstClue else { return }
        present(clue)
    }

    func foundIt() {
        guard case .find(let clue) = step else { return }
        currentRoom = clue.room
        if let room = clue.room { visitedRooms.insert(room) }
        let isLast = foundCount + 1 >= targetCount
        run("Opening the case file", again: foundIt) { [self] in
            let visit = try await engine.arrival(at: clue.object, isLast: isLast)
            notes.append(CaseNote(object: visit.object, evidence: visit.evidence))
            evidenceUnlocked = visit.guess == nil
            guessed = nil
            step = .atObject(visit)
        }
    }

    /// Any guess reveals the evidence, which shows whether it was right.
    func guess(_ index: Int) {
        guard case .atObject = step, guessed == nil else { return }
        guessed = index
        evidenceUnlocked = true
    }

    func skipGuess() { evidenceUnlocked = true }

    func follow(_ lead: Lead) {
        run("Following the lead", again: { [self] in follow(lead) }) { [self] in
            present(try await engine.clue(for: lead.objectID))
        }
    }

    func closeCase() {
        run("Solving the case", again: closeCase) { [self] in
            ending = try await engine.conclusion()
            screen = .end
        }
    }

    func tryAgain() { retry?() }

    // MARK: Helpers

    /// Shows a loading step while the story server works; on failure, a step to try again.
    private func run(_ message: String, again: @escaping () -> Void, _ work: @escaping () async throws -> Void) {
        step = .loading(message)
        retry = again
        Task {
            do {
                try await work()
            } catch {
                step = .failed("The story server didn't answer. Check that it's running, then try again.")
            }
        }
    }

    private func present(_ clue: Clue) {
        activeClue = clue
        step = .find(clue)
    }

    private func resetStory() {
        step = .loading("")
        theCase = nil
        notes = []
        ending = nil
        evidenceUnlocked = false
        guessed = nil
        activeClue = nil
        firstClue = nil
        currentRoom = nil
        visitedRooms = []
        rating = 0
        retry = nil
    }
}
