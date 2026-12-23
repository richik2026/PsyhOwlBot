"""Personal 22-arcana convention, see https://matrixofdestiny.io/destiny-matrix-calculation-method
Each operation reduces its own result. The derived chart is symbolic, not a medical assessment.
"""
from datetime import date

# Clockwise from the left (age zero). Each ray runs from the exterior inward.
RAYS = ("День", "Мужская линия сверху", "Месяц", "Женская линия сверху",
        "Год", "Мужская линия снизу", "Основание", "Женская линия снизу")
ROWS = ("Сахасрара", "Аджна", "Вишудха", "Анахата", "Манипура", "Свадхистана", "Муладхара")


def arc(*values):
    n = sum(values)
    while n > 22:
        n = sum(map(int, str(n)))
    return n


def decade(left, right):
    mid = arc(left, right)
    first, last = arc(left, mid), arc(mid, right)
    early, late = arc(left, first), arc(last, right)
    return [left, early, early, first, arc(first, mid), mid, arc(mid, last), last, late, late]


def matrix(day):
    born = date.fromisoformat(day)
    a, b, c = arc(born.day), born.month, arc(*map(int, str(born.year)))
    d = arc(a, b, c)
    center = arc(a, b, c, d)
    rim = [a, arc(a,b), b, arc(b,c), c, arc(c,d), d, arc(d,a)]
    rays, ages = [], []
    for i, outer in enumerate(rim):
        near = arc(outer, center)
        ray = [outer, arc(outer, near), near]
        if i % 2 == 0:
            ray.append(arc(near, center))
        rays.append(ray)
        ages.extend(decade(outer, rim[(i+1) % 8]))
    x, y = rays[6][2], rays[4][2]
    junction = arc(x,y)
    sky, earth = arc(b,d), arc(a,c)
    male, female = arc(rim[1],rim[5]), arc(rim[3],rim[7])
    personal, social = arc(sky,earth), arc(male,female)
    spiritual = arc(personal,social)
    pairs = [*zip(rays[0],rays[2]), (center,center), (y,x), (c,d)]
    return dict(center=center, rays=rays, ages=ages,
        lines={"Таланты":rays[2][:3], "Кармический хвост":[x,rays[6][1],d],
               "Отношения":[x,arc(x,junction),junction], "Деньги":[junction,arc(y,junction),y],
               "Мужская линия":[rim[1],rim[5],male], "Женская линия":[rim[3],rim[7],female]},
        purpose={"Небо":sky,"Земля":earth,"Личное":personal,"Социальное":social,
                 "Духовное":spiritual,"Планетарное":arc(social,spiritual)},
        rows={name:[l,r,arc(l,r)] for name,(l,r) in zip(ROWS,pairs)})


def context(data):
    def numbers(values):
        return "–".join(map(str,values))
    def labels(mapping):
        return ", ".join(f"{key} {numbers(value)}" for key,value in mapping.items())
    return "\n".join([
        "Матрица судьбы, 22 аркана. Центр " + str(data["center"]),
        "Лучи снаружи внутрь: " + labels(dict(zip(RAYS,data["rays"]))),
        labels(data["lines"]), "Предназначения: " + ", ".join(f"{k} {v}" for k,v in data["purpose"].items()),
        "Символические ряды (физика, энергия, эмоции): " + labels(data["rows"]),
        "Арканы по полным годам, по порядку от первого возраста до последнего: " +
        ", ".join(f"{i}–{i+9} лет {numbers(data['ages'][i:i+10])}" for i in range(0,80,10))])
