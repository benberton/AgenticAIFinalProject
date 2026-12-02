import Foundation

// MARK: - Choices at the start (business case, Section 4)

protocol PickerOption: CaseIterable, Identifiable, Hashable where AllCases: RandomAccessCollection {
    var title: String { get }
    var detail: String { get }
}

enum VisitLength: String, PickerOption {
    case short, medium, long
    var id: Self { self }
    var title: String {
        switch self {
        case .short: "About 30 minutes"
        case .medium: "About an hour"
        case .long: "Two hours or more"
        }
    }
    var detail: String { "\(objectCount) objects" }
    /// The story ends after this many objects.
    var objectCount: Int {
        switch self {
        case .short: 3
        case .medium: 5
        case .long: 8
        }
    }
}

enum AgeGroup: String, PickerOption {
    case child, teen, adult
    var id: Self { self }
    var title: String {
        switch self {
        case .child: "Under 12"
        case .teen: "12 to 17"
        case .adult: "Adult"
        }
    }
    var detail: String {
        switch self {
        case .child: "Gentle and playful"
        case .teen: "Adventurous, with puzzles"
        case .adult: "Richer detail and history"
        }
    }
}

struct Preferences {
    var length: VisitLength?
    var age: AgeGroup?
    /// What the visitor typed they are interested in.
    var interest = ""

    /// Prototype: empty choices fall back to defaults so you can click through.
    var visitLength: VisitLength { length ?? .short }
    var trimmedInterest: String { interest.trimmingCharacters(in: .whitespacesAndNewlines) }
}

// MARK: - Story content

/// One passage of the ending. Facts are quoted from the museum's records.
struct Segment: Hashable {
    enum Kind: Hashable {
        case story
        case fact(source: String)
    }
    let kind: Kind
    let text: String

    static func story(_ text: String) -> Segment { Segment(kind: .story, text: text) }
    static func fact(_ text: String, source: String) -> Segment { Segment(kind: .fact(source: source), text: text) }
}

struct MuseumObject: Identifiable, Hashable {
    let id: String
    let name: String
    /// Where it comes from, e.g. "Côte d'Ivoire".
    let place: String
    let date: String
    /// Photo of the object, when the museum data has one.
    var imageURL: URL? = nil
}

/// The case the visitor solves: a question, and the invented client who asks it.
struct Case: Hashable {
    let title: String
    let question: String
    let briefing: String
}

/// The clue to the next object, and how to get there.
struct Clue: Hashable {
    let object: MuseumObject
    let text: String
    /// The way, as short steps, e.g. ["East door into Room 21 · Mali", "West door into Room 19 · Masks"].
    var steps: [String] = []
    /// Where the visitor starts from, and which room the object is in (simulated exhibition).
    /// The app points to the room only: the clue and the photo help find the object there.
    var fromRoom: Int? = nil
    var room: Int? = nil
    var roomName: String? = nil
    /// Why the object is placed in this room: the room text describes it, or a guess by region.
    var placementWhy: String? = nil
    var placementFromRoomText = false
}

/// A museum fact the visitor collects at an object.
struct Evidence: Hashable {
    let text: String
    let source: String
}

/// The client's question at an object: the visitor guesses, then the evidence settles it.
struct Guess: Hashable {
    let question: String
    let options: [String]
    let answerIndex: Int
}

/// Where the case can go next.
struct Lead: Identifiable, Hashable {
    var id: String { objectID }
    let text: String
    let objectID: String
    let name: String
    let imageURL: URL?
    let location: String
}

/// What happens at an object: look, collect the evidence, think, pick the next lead.
struct Visit: Hashable {
    let object: MuseumObject
    /// Nil when the story server wrote this step without the agent: the evidence shows at once.
    let guess: Guess?
    let evidence: [Evidence]
    let deduction: String
    let leads: [Lead]
}

struct Opening {
    let theCase: Case
    let firstClue: Clue
    var exhibition: ExhibitionPlan? = nil
}

/// After the story: where to read more, and what else to see.
struct Explore: Hashable {
    struct Link: Hashable { let name: String; let url: URL }
    struct Suggestion: Hashable { let name: String; let imageURL: URL?; let location: String }
    let readMore: [Link]
    let stillToDiscover: [Suggestion]
    let roomsNotVisited: [String]
}

struct Ending {
    let solution: [Segment]
    let nextQuestion: String
    var explore: Explore? = nil
}

/// What the story agent does: the story server (backend/agent/).
protocol StoryEngine {
    func opening(for prefs: Preferences) async throws -> Opening
    func clue(for objectID: String) async throws -> Clue
    /// `isLast` is true when the visitor has found enough objects for their time.
    func arrival(at object: MuseumObject, isLast: Bool) async throws -> Visit
    func conclusion() async throws -> Ending
}
