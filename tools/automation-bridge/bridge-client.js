// Included immediately after the "ui" directive in the packaged script.
// The user-authorized shell service accepts only this application's UID.
var fundAutomation = (function () {
    function request(q) {
        try {
            var line = Packages.com.goz.fundbridge.BridgeClient.request(JSON.stringify(q));
            if (line == null) throw new Error("自动化连接中断");
            var reply = JSON.parse(String(line));
            if (!reply.ok) throw new Error(reply.error || "自动化操作失败");
            return reply.result;
        } catch (e) {
            throw new Error("自动化服务不可用或操作已停止：" + (e.message || e) + "。请重新打开基金辅助检查连接。");
        }
    }
    function Node(row, lookup) { this.row = row; this.lookup = lookup; }
    Node.prototype.text = function () { return this.row.text; };
    Node.prototype.desc = function () { return this.row.desc; };
    Node.prototype.id = function () { return this.row.id; };
    Node.prototype.clickable = function () { return this.row.clickable; };
    Node.prototype.bounds = function () {
        var b = this.row.bounds;
        return new android.graphics.Rect(b[0], b[1], b[2], b[3]);
    };
    Node.prototype.parent = function () { return this.lookup[this.row.parent] || null; };
    Node.prototype.click = function () {
        return request({ op: "nodeClick", handle: this.row.handle, packageName: this.row.packageName });
    };
    function collection(rows) {
        rows.size = function () { return rows.length; };
        rows.get = function (i) { return rows[i]; };
        return rows;
    }
    function selector(field, target, mode) {
        return {
            find: function () {
                var data = request({ op: "snapshot" }), lookup = {}, found = [];
                data.nodes.forEach(function (row) { lookup[row.handle] = new Node(row, lookup); });
                data.nodes.forEach(function (row) {
                    var value = String(row[field] || ""), match;
                    if (mode === "regex") { target.lastIndex = 0; match = target.test(value); }
                    else if (mode === "contains") match = value.indexOf(String(target)) >= 0;
                    else match = value === String(target);
                    if (match) found.push(lookup[row.handle]);
                });
                return collection(found);
            },
            findOne: function (timeout) {
                var until = Date.now() + (timeout == null ? 6000 : timeout);
                do {
                    var found = this.find();
                    if (found.length) return found[0];
                    if (Date.now() >= until) break;
                    sleep(Math.min(100, Math.max(1, until - Date.now())));
                } while (Date.now() < until);
                return null;
            },
            exists: function () { return this.find().length > 0; }
        };
    }
    function action(op, fields) {
        var q = fields || {}; q.op = op; q.packageName = request({ op: "foreground" });
        return request(q);
    }
    return {
        request: request,
        text: function (s) { return selector("text", s); },
        textContains: function (s) { return selector("text", s, "contains"); },
        textMatches: function (re) { return selector("text", re instanceof RegExp ? re : new RegExp(re), "regex"); },
        desc: function (s) { return selector("desc", s); },
        id: function (s) { return selector("id", s); },
        className: function (s) { return selector("className", s); },
        currentPackage: function () { return request({ op: "foreground" }); },
        click: function (x, y) { return action("tap", { x: x, y: y }); },
        back: function () { return action("back"); },
        swipe: function (x, y, x2, y2, duration) { return action("swipe", { x: x, y: y, x2: x2, y2: y2, duration: duration || 400 }); }
    };
})();
var text = fundAutomation.text;
var textContains = fundAutomation.textContains;
var textMatches = fundAutomation.textMatches;
var desc = fundAutomation.desc;
var id = fundAutomation.id;
var className = fundAutomation.className;
var currentPackage = fundAutomation.currentPackage;
var currentActivity = function () { return "自动化模式 / " + currentPackage(); };
var click = fundAutomation.click;
var back = fundAutomation.back;
var swipe = fundAutomation.swipe;
android.util.Log.i("FundAutomation", "Shizuku script adapter loaded");
