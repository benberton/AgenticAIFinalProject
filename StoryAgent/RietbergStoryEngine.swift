import Foundation

/// Story engine backed by the story server (backend/agent/): the server finds objects in the
/// museum database and its AI agent writes the case. Evidence is checked by the server and is
/// verbatim museum data.
actor RietbergStoryEngine: StoryEngine {
    static let baseURL = URL(string: "http://localhost:8000")!

    private var session: String?

    // MARK: StoryEngine

    func opening(for prefs: Preferences) async throws -> Opening {
        let r: StartResponse = try await post("story/start", [
            "interest": prefs.trimmedInterest,
            "age": prefs.age?.rawValue ?? "",
            "count": prefs.visitLength.objectCount,
        ])
        session = r.session
        return Opening(theCase: Case(title: r.title, question: r.question, briefing: r.briefing),
                       firstClue: r.clue.clue, exhibition: r.exhibition)
    }

    func clue(for objectID: String) async throws -> Clue {
        let r: ClueResponse = try await post("story/clue", ["session": session ?? "", "object": objectID])
        return r.clue.clue
    }

    func arrival(at object: MuseumObject, isLast: Bool) async throws -> Visit {
        let r: ArriveResponse = try await post("story/arrive", [
            "session": session ?? "", "object": object.id, "is_last": isLast,
        ])
        return Visit(
            object: object, look: r.look,
            check: r.question.map { CheckQuestion(question: $0.question, options: $0.options, answerIndex: $0.answerIndex) },
            evidence: r.evidence.map { Evidence(text: $0.text, source: $0.source) },
            deduction: r.deduction,
            leads: r.choices.map {
                Lead(text: $0.text.hasSuffix(".") ? String($0.text.dropLast()) : $0.text, objectID: $0.object, name: $0.name,
                     imageURL: $0.imageUrl.flatMap(URL.init(string:)), location: $0.where)
            })
    }

    func conclusion() async throws -> Ending {
        let r: EndResponse = try await post("story/end", ["session": session ?? ""])
        let e = r.explore
        return Ending(
            solution: r.narration.map(\.segment), nextQuestion: r.nextQuestion,
            explore: Explore(
                readMore: e.found.compactMap { f in URL(string: f.url).map { Explore.Link(name: f.name, url: $0) } },
                stillToDiscover: e.stillToDiscover.map {
                    Explore.Suggestion(name: $0.name, imageURL: $0.imageUrl.flatMap(URL.init(string:)), location: $0.where)
                },
                roomsNotVisited: e.roomsNotVisited.map { "Room \($0.room) · \($0.name)" }))
    }

    // MARK: Network

    private func post<T: Decodable>(_ path: String, _ body: [String: Any]) async throws -> T {
        var request = URLRequest(url: Self.baseURL.appending(path: path))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        request.timeoutInterval = 120   // the agent can take a while
        let (data, response) = try await URLSession.shared.data(for: request)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw URLError(.badServerResponse) }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try decoder.decode(T.self, from: data)
    }
}

// MARK: - Server responses

/// A museum object as the story server returns it (see backend/rag/museum.py).
private struct CatalogueObject: Decodable {
    let id: String
    let name: String
    let place: String
    let date: String
    let imageUrl: String?

    var museumObject: MuseumObject {
        MuseumObject(id: id, name: name, place: place, date: Self.tidy(date), imageURL: imageUrl.flatMap(URL.init(string:)))
    }

    /// "1975 (1975–1975)" -> "1975": drop a range that only repeats the date.
    static func tidy(_ date: String) -> String {
        guard let open = date.firstIndex(of: "("), date.hasSuffix(")") else { return date }
        let head = date[..<open].trimmingCharacters(in: .whitespaces)
        let range = date[date.index(after: open)..<date.index(before: date.endIndex)].split(separator: "–")
        return range.count == 2 && range[0] == range[1] && head == range[0] ? head : date
    }
}

private struct ServerSegment: Decodable {
    let kind: String
    let text: String
    let source: String?

    var segment: Segment {
        kind == "fact" ? .fact(text, source: source ?? "Museum Rietberg") : .story(text)
    }
}

private struct ServerClue: Decodable {
    let object: CatalogueObject
    let text: String
    let roomName: String?
    let steps: [String]?
    let fromRoom: Int?
    let room: Int?
    let `case`: String?
    let placement: Placement?
    struct Placement: Decodable { let evidence: String; let why: String }

    var clue: Clue {
        Clue(object: object.museumObject, text: text, steps: steps ?? [], fromRoom: fromRoom, room: room,
             roomName: roomName, caseID: `case`, placementWhy: placement?.why,
             placementFromRoomText: placement?.evidence == "room text")
    }
}

private struct StartResponse: Decodable {
    let session: String
    let title: String
    let question: String
    let briefing: String
    let clue: ServerClue
    let exhibition: ExhibitionPlan?
}

private struct ClueResponse: Decodable { let clue: ServerClue }

private struct ArriveResponse: Decodable {
    struct Question: Decodable { let question: String; let options: [String]; let answerIndex: Int }
    struct Fact: Decodable { let text: String; let source: String }
    struct Choice: Decodable { let text: String; let object: String; let name: String; let imageUrl: String?; let `where`: String }
    let look: String
    let question: Question?
    let evidence: [Fact]
    let deduction: String
    let choices: [Choice]
}

private struct EndResponse: Decodable {
    struct Found: Decodable { let name: String; let url: String }
    struct Suggestion: Decodable { let name: String; let imageUrl: String?; let `where`: String }
    struct Room: Decodable { let room: Int; let name: String }
    struct ExploreData: Decodable { let found: [Found]; let stillToDiscover: [Suggestion]; let roomsNotVisited: [Room] }
    let narration: [ServerSegment]
    let nextQuestion: String
    let explore: ExploreData
}
