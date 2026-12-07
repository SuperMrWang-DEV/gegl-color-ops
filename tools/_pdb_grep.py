from gi.repository import Gimp
names = [p for p in Gimp.get_pdb().query_procedures(".*filter.*")[1]]
for n in sorted(set(x.get_name() for x in names)):
    print(n)
