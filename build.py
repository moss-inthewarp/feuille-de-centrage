"""Construire avec python build.py classeur.numbers application.html (pip install numbers-parser)."""
import ast
import json
import re
import sys
from pathlib import Path

from numbers_parser import Document
from numbers_parser.cell import MergedCell


def address(row, col):
    return chr(65 + col) + str(row + 1)


def expression(formula, sheet, names):
    # Tokeniser les chaînes avant les références pour conserver les libellés.
    aliases = {name:i for i,name in enumerate(names)}
    aliases.update({n.split("::")[1]:i for i,n in enumerate(names) if sum(m.split("::")[1] == n.split("::")[1] for m in names)==1})
    prefix = "|".join(map(re.escape, sorted(aliases,key=len,reverse=True)))
    ref = r"(?:(?:" + prefix + r")::)?\$?[A-Z]+\$?\d+(?::\$?[A-Z]+\$?\d+)?"
    def replace(match):
        token = match.group()
        if token.startswith('"'):
            return token
        parts = token.replace("$", "").rsplit("::", 1)
        table = aliases[parts[0]] if len(parts) == 2 else sheet
        return f"cell({table},{parts[-1]!r})"
    code = re.sub(r'"[^"]*"|' + ref, replace, formula)
    code = code.translate(str.maketrans({"×":"*", "÷":"/", "≤":"≤", "≥":"≥"}))
    code = code.replace("=", "==").replace("≤","<=").replace("≥",">=").replace("≠","!=")
    code = re.sub(r"(\d+(?:\.\d+)?)%", r"(\1/100)", code)
    def tree(node):
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name) and node.id in ("TRUE","FALSE"):
            return node.id == "TRUE"
        if isinstance(node, ast.Call) and node.func.id in ("cell","SUM","IF","IFERROR","ROUNDUP","ROUNDDOWN"):
            return [node.func.id, *map(tree,node.args)]
        if isinstance(node, ast.BinOp):
            return [type(node.op).__name__,tree(node.left),tree(node.right)]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op,ast.USub):
            return ["Mult",-1,tree(node.operand)]
        if isinstance(node, ast.Compare) and len(node.ops)==1:
            return [type(node.ops[0]).__name__,tree(node.left),tree(node.comparators[0])]
        raise ValueError(formula)
    return tree(ast.parse(code,mode="eval").body)


def convert(source):
    tables = [(s.name,t) for s in Document(source).sheets for t in s.tables]
    names = [s+"::"+t.name for s,t in tables]
    result = []
    for index,(name,table) in enumerate(tables):
        cells = {}
        for row in table.rows():
            for c in row:
                if isinstance(c,MergedCell):
                    continue
                val = c.value
                if hasattr(val,"isoformat"):
                    val = val.isoformat()[:10]
                entry = {"v": val}
                if c.is_formula:
                    entry["f"] = expression(c.formula,index,names)
                if c.size and c.size != (1,1):
                    entry["span"] = list(c.size)
                if "%" in str(c.formatted_value) and isinstance(val,(int,float)):
                    entry["percent"] = True
                cells[address(c.row,c.col)] = entry
        result.append(dict(name=name if name!="Data" else table.name, rows=table.num_rows,cols=table.num_cols,cells=cells))
    return result


if __name__ == "__main__":
    data=json.dumps(convert(sys.argv[1]),ensure_ascii=False).replace("<","\\u003c")
    page=Path(__file__).with_name("index.html").read_text()
    Path(sys.argv[2]).write_text(page.replace('id="model">[]','id="model">'+data))
