import Foundation

public enum Category: String, Sendable, Equatable, Decodable, CaseIterable {
    case news, tech, sports, culture
    /// Any category string this client version does not know.
    case unknown
}

/// One article as served by `GET /v1/articles` and `GET /v1/articles/<id>`. See TASK.md / API notes
/// for the wire format.
public struct Article: Sendable, Equatable, Identifiable, Decodable {
    public var id: String
    public var title: String
    public var author: String?
    public var publishedAt: Date
    public var updatedAt: Date?
    public var category: Category
    public var imagePath: String?
    public var tags: [String]

    public init(id: String, title: String, author: String? = nil, publishedAt: Date, updatedAt: Date? = nil,
                category: Category = .news, imagePath: String? = nil, tags: [String] = []) {
        self.id = id
        self.title = title
        self.author = author
        self.publishedAt = publishedAt
        self.updatedAt = updatedAt
        self.category = category
        self.imagePath = imagePath
        self.tags = tags
    }

    enum CodingKeys: String, CodingKey {
        case id, title, author, category, tags
        case publishedAt = "published_at"
        case updatedAt = "updated_at"
        case imagePath = "image_url"
    }

    public init(from decoder: any Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(String.self, forKey: .id)
        title = try c.decode(String.self, forKey: .title)
        author = try c.decodeIfPresent(String.self, forKey: .author)
        publishedAt = try c.decode(Date.self, forKey: .publishedAt)
        updatedAt = try c.decodeIfPresent(Date.self, forKey: .updatedAt)
        let rawCategory = try c.decode(String.self, forKey: .category)
        category = Category(rawValue: rawCategory) ?? .unknown
        imagePath = try c.decodeIfPresent(String.self, forKey: .imagePath)
        tags = try c.decodeIfPresent([String].self, forKey: .tags) ?? []
    }
}

public struct FeedPage: Sendable, Equatable, Decodable {
    public var articles: [Article]
    /// Cursor for the next page; `nil` on the last page.
    public var nextCursor: String?

    public init(articles: [Article], nextCursor: String?) {
        self.articles = articles
        self.nextCursor = nextCursor
    }

    enum CodingKeys: String, CodingKey {
        case articles
        case nextCursor = "next_cursor"
    }

    public init(from decoder: any Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        articles = try c.decode([Article].self, forKey: .articles)
        nextCursor = try c.decodeIfPresent(String.self, forKey: .nextCursor)
    }
}
