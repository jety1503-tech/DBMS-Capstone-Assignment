// Paste these into MongoDB Compass (MONGOSH tab) or mongosh to demonstrate the syllabus concepts.
use fintrack

// Comparison + logical operators
db.transactions.find({ type: "expense", amount: { $gte: 1000, $lte: 5000 }, status: "completed" })
db.transactions.find({ $or: [{ category: "Food" }, { category: "Travel" }], $and: [{ type: "expense" }] })

// Projection, sorting, limiting
db.users.find({ role: "member" }, { name: 1, email: 1, role: 1, _id: 0 }).limit(5)
db.transactions.find({ type: "expense" }).sort({ amount: -1 }).limit(5)

// Aggregation: $match, $group, $sort, $limit, $project
db.transactions.aggregate([
  { $match: { type: "expense", status: "completed" } },
  { $group: { _id: "$category", totalSpent: { $sum: "$amount" }, transactionCount: { $sum: 1 } } },
  { $sort: { totalSpent: -1 } }, { $limit: 5 },
  { $project: { _id: 0, category: "$_id", totalSpent: 1, transactionCount: 1 } }
])

// $lookup + $unwind: rank users by expenditure
db.transactions.aggregate([
  { $match: { type: "expense", status: "completed" } },
  { $group: { _id: "$userId", total: { $sum: "$amount" } } },
  { $sort: { total: -1 } }, { $limit: 5 },
  { $lookup: { from: "users", localField: "_id", foreignField: "_id", as: "user" } },
  { $unwind: "$user" },
  { $project: { _id: 0, name: "$user.name", role: "$user.role", total: 1 } }
])

// $unwind on an embedded array (approval history)
db.approval_requests.aggregate([
  { $unwind: "$history" },
  { $group: { _id: "$history.action", count: { $sum: 1 } } }
])

// Hierarchy: every descendant of one user (hierarchyPath is a multikey-indexed array)
db.users.find({ hierarchyPath: "PUT_A_USER_ID_HERE" }, { name: 1, role: 1 })

// Index performance: collection scan vs compound index
db.transactions.find({ userId: "PUT_A_USER_ID_HERE" }).sort({ date: -1 }).hint({ $natural: 1 }).explain("executionStats")
db.transactions.find({ userId: "PUT_A_USER_ID_HERE" }).sort({ date: -1 }).hint({ userId: 1, date: -1 }).explain("executionStats")
