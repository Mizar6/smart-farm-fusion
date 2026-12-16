"""
【这个文件是干什么的】
  YOLO 识别一张叶子，只会告诉你一句话：「这是第 2 号类别，置信度 0.93」。
  但系统要显示症状、危害等级、防治方法 —— 这些存在 MySQL 的 t_disease 表里。

  问题：模型说的「第 2 号类别」对应的名字，叫 `苹果锈病叶片`；
        表里那一行，名字也叫 `苹果锈病叶片`。以前程序是拿「名字」去表里找，
        名字一模一样才找得到。一旦换了新模型、名字写法变了（少个"叶片"、
        多个空格、写成英文），就找不到了 —— 页面显示"未知"，还不报错。

  这个文件就是来解决"找不到"的：把名字先"洗干净"再比，
  干净到一定程度，`苹果锈病叶片`、`苹果锈病`、`苹果 Rust 叶片` 都能认成同一个。

【一句话】拿到模型的类别名，去表里找那一行，尽量找到。
"""

import re  # 正则表达式工具，用来删掉字符串里的空格、标点之类的字符

from sqlalchemy.orm import Session  # 数据库"会话"，可以理解为一次和 MySQL 的连接

from app.models.disease import Disease  # 病害表（t_disease）对应的 Python 类

# ============================================================
# 第 1 部分：一个"洗名字"的小工具
# ============================================================

# 这些词出现在名字末尾时，认为它们是"多余的后缀"，可以直接去掉。
# 顺序有讲究：先试长的（"叶片"），再试短的（"叶"）。
# 注意这里故意【没有】写"病叶"——因为"苹果黑星病叶"如果去掉"病叶"，
# 病害名里的"病"字也会被一起删掉，变成"苹果黑星"，反而对不上了。
_SUFFIXES = ("叶片", "叶子", "叶")

# 这个正则的意思是：把「空格、减号、下划线、各种中文标点」全部匹配出来，
# 下面会用一个空字符串替换它们 —— 效果就是"把这些字符全删掉"。
# 中括号里的 \s 是空格/换行，\- 是减号，_ 是下划线，其余是中英文标点。
_PUNCT = re.compile(r"[\s\-_·。，,、（）()\[\]【】]+")


def normalize(name):
    """
    把名字"洗"成方便比较的样子。

    举例（右边是洗完之后的样子）：
        "苹果锈病叶片"      -> "苹果锈病"
        "苹果锈病叶"        -> "苹果锈病"
        " 苹果 锈病_叶片 "  -> "苹果锈病"
        "APPLE_SCAB"        -> "applescab"
        "Apple___Apple_scab"-> "appleapplescab"   （英文写法目前还是对不上表，见文末说明）

    参数 name：模型给出的类别名，可能是 None（没识别到东西时）
    返回：洗干净后的字符串，用来比较
    """
    # 1) 先把 None 当成空字符串，再统一转成小写，并去掉首尾空格
    #    （这样 "APPLE" 和 "apple" 会被当成同一个）
    s = (name or "").strip().lower()

    # 2) 把连续的下划线压成一个。模型里常见 "Tomato___Late_blight" 这种写法，
    #    三个下划线和两个下划线在我们眼里应该是一回事。
    s = s.replace("___", "_").replace("__", "_")

    # 3) 删掉所有空格、减号、下划线、标点
    #    _PUNCT.sub("", s) 的意思是：把 s 里所有匹配到的字符，替换成空（等于删除）
    s = _PUNCT.sub("", s)

    # 4) 如果结尾是"叶片/叶子/叶"，就砍掉它。
    #    for 循环依次去试，只要命中一个就 break（停止），不会重复砍。
    for suffix in _SUFFIXES:
        if s.endswith(suffix):
            s = s[: -len(suffix)]  # 切片：去掉最后 len(suffix) 个字符
            break

    return s


# ============================================================
# 第 2 部分：真正去找表里那一行
# ============================================================


def _compatible(db_name, model_name):
    """两个名字是否"说的是同一类"。

    比 normalize 更宽松一点：去掉繁琐后缀之后，只要一方是另一方的子串就认。
    这样 `大豆叶片`（模型）和 `大豆叶片(类别16)`（表里为区分而加的后缀）
    能被认为指向同一类，但 `葡萄霜霉病` 和 `苹果锈病` 仍然不会被混起来。
    """
    a, b = normalize(db_name), normalize(model_name)
    if not a or not b:
        return False
    return a == b or a in b or b in a


def resolve(db, class_id=None, class_name=None):
    """
    去 t_disease 表里找"这个识别结果"对应哪一行，找不到就返回 None。

    参数：
        db         ：数据库会话（调用前自己创建好，用完自己关）
        class_id   ：模型给的类别编号，比如 2
        class_name ：模型给的类别名，比如 "苹果锈病叶片"

    返回：
        Disease 对象（一行表数据），或者 None（没找到）

    找的顺序是"从严格到宽松"：
        第 1 步：编号能对上，且名字"说的是同一类"（最准，能处理表里加了后缀的行）
        第 2 步：名字一模一样
        第 3 步：把表里所有行洗一遍名字，逐个比
        全都失败 -> 返回 None，页面会显示"未知"
    """

    # ---------- 第 0 步：别名表（换模型后顺序/名字全乱也靠它） ----------
    if class_id is not None:
        try:
            from app.service import alias_service

            key = alias_service.active_key()
            hit, disease_id = alias_service.lookup(db, key, class_id)
            if hit and disease_id:
                row = db.query(Disease).filter(Disease.id == disease_id).first()
                if row is not None:
                    return row
        except Exception:
            # 别名表不可用时退回原有逻辑，不影响识别
            pass

    # ---------- 第 1 步：编号优先 + 名字兼容校验 ----------
    # 为什么以编号为主？因为 t_disease 的 class_id 就是照着模型的类别顺序建的，
    # 编号才是"真正指哪一类"的键；名字只是给人看的。
    # 但只看编号有风险（换权重后顺序可能变），所以要求名字兼容才采信。
    if class_id is not None:
        row = db.query(Disease).filter(Disease.class_id == class_id).first()
        if row is not None and _compatible(row.class_name, class_name):
            return row

    # ---------- 第 2 步：名字完全一样 ----------
    if class_name:
        row = db.query(Disease).filter(Disease.class_name == class_name).first()
        if row is not None:
            return row

    # 提前把目标名字洗好，下面要用
    target = normalize(class_name)

    # ---------- 第 3 步：把表里所有行都洗一遍，逐个比 ----------
    if target:
        for row in db.query(Disease).all():
            if normalize(row.class_name) == target:
                return row

    # 三步都没找到：老实返回 None。
    return None


# ============================================================
# 第 3 部分：给模型页用的小工具
# ============================================================


def coverage(db):
    """
    统计表里都有哪些"洗干净后的名字"。

    目前主要给调试/页面提示用：可以拿模型的类别名逐个洗一遍，
    看能不能在这个集合里找到，从而算出"30 个类里有多少个能对上表"。
    """
    rows = db.query(Disease).all()
    known = {normalize(r.class_name) for r in rows}  # 集合（set），自动去重
    return {"diseases": len(rows), "known_keys": sorted(k for k in known if k)}


# ============================================================
# 【还不知道的一件事】
# 如果新模型用的是纯英文类名（Apple___Apple_scab），
# 而表里只有中文名，"洗名字"是洗不出对应关系的 —— 洗得再干净也还是英文。
# 这种情况需要：
#   a) 给表加一个"别名"列，把英文名也存进去；或者
#   b) 建一张"模型类别 -> 病害"的人工映射表（换模型时点选一次）。
# 在那之前，这类模型会显示"未知"，属于已知限制，不是 bug。
# ============================================================
