from django import template
register = template.Library()

@register.filter
def to(start, end):
    # usage: {% for i in 1|to:36 %}...
    start = int(start)
    end = int(end)
    return range(start, end + 1)
