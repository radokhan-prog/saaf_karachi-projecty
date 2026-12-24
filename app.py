import streamlit as st
import analysis, database as db

st.set_page_config(page_title="Saaf Karachi", page_icon="🧹", layout="wide")
db.init()
db.add_samples()  # only fills an empty database
ICON = {"Reported": "🔴", "Assigned": "🟠", "Cleaned": "🔵", "Closed": "🟢", "Reopened": "🟣", "Rejected": "⚫"}

def flash(msg):
    st.session_state.msg = msg
    st.rerun()

st.title("Saaf Karachi")
st.caption("A spot is not clean until a neighbour says it is.")
if "msg" in st.session_state:
    st.success(st.session_state.pop("msg"))
role = st.sidebar.radio("I am a", ["Citizen", "Admin", "Collector", "Dashboard"])
if role in ("Admin", "Collector"):
    try:
        code = st.secrets.get("passcode")
    except FileNotFoundError:
        code = None
    typed = st.sidebar.text_input("Staff passcode", type="password")
    if not code or typed != str(code):
        st.info("Enter the staff passcode in the sidebar." if code else "Staff screens are locked: no passcode is set.")
        st.stop()

reports, events = db.load()
df = analysis.enrich(reports, events)
if df.is_sample.any():
    st.sidebar.warning("Includes made-up sample data.")

def proof(row):
    for col, key, label in zip(st.columns(2), ["before_photo", "after_photo"], ["Before", "After"]):
        if isinstance(row[key], str):
            col.image(str(db.PHOTOS / row[key]), caption=label)
        else:
            col.caption(f"{label}: no photo")

def keep(upload):
    try:
        return db.save_photo(upload)
    except (OSError, SyntaxError, ValueError):
        st.error("That file is not a readable photo. Choose another.")
        st.stop()

def card(rid, row):
    st.markdown(f"**#{rid} {row.area}, {row.landmark}**")
    st.write(f"{ICON[row.status]} {row.status}, {row['type']}, {row.supporters} supporters")

if role == "Citizen":
    new, track = st.tabs(["Report garbage", "Track a report"])
    with new:
        area = st.selectbox("Area", db.AREAS)
        n = st.session_state.setdefault("n", 0)
        landmark = st.text_input("Landmark", placeholder="Near the school gate", key=f"l{n}")
        kind = st.selectbox("Type", db.TYPES)
        photo = st.file_uploader("Photo of the spot", type=["jpg", "jpeg", "png"], key=f"f{n}")
        dup = db.find_duplicate(area, landmark) if landmark.strip() else None
        if dup:
            st.info(f"This spot is already reported as #{dup}. Add your support instead.")
            done = st.session_state.setdefault("supported", set())
            if st.button("Support this report", disabled=dup in done):
                done.add(dup)
                db.support(dup)
                flash(f"You supported report #{dup}.")
        elif st.button("Send report", type="primary"):
            if landmark.strip() and photo:
                new_id = db.create(area, landmark, kind, keep(photo))
                st.session_state.n += 1
                flash(f"Report sent. Your report ID is {new_id}.")
            else:
                st.error("Add a landmark and a photo, then send again.")
    with track:
        rid = st.number_input("Report ID", min_value=1, step=1)
        if rid in df.index:
            row = df.loc[rid]
            card(rid, row)
            proof(row)
            for e in events[events.report_id == rid].itertuples():
                st.caption(f"{e.at:%d %b, %H:%M}: {e.status}")
            if row.status == "Cleaned":
                yes, no = st.columns(2)
                if yes.button("Yes, it is clean", type="primary"):
                    db.move(rid, "Closed")
                    flash("Thank you. The report is closed.")
                if no.button("No, still dirty"):
                    db.move(rid, "Reopened")
                    flash("The report is reopened.")
        else:
            st.caption("No report with this ID.")
elif role == "Admin":
    st.subheader("Waiting for a collector, most urgent first")
    queue = df[df.status.isin(["Reported", "Reopened"])].sort_values("priority", ascending=False)
    if queue.empty:
        st.info("Nothing is waiting.")
    for rid, row in queue.head(10).iterrows():
        with st.container(border=True):
            card(rid, row)
            st.caption(f"Priority {row.priority:.0f}: {row.age_days:.0f} days old, reopened {row.reopens} times")
            if isinstance(row.before_photo, str):
                st.image(str(db.PHOTOS / row.before_photo), width=250)
            who = st.selectbox("Collector", ["Rashid", "Aslam"], key=f"w{rid}")
            if st.button("Assign", key=f"a{rid}", type="primary"):
                db.move(rid, "Assigned", collector=who)
                flash(f"#{rid} assigned to {who}.")
            if row.status == "Reported" and st.button("Reject as fake", key=f"r{rid}"):
                db.move(rid, "Rejected")
                flash(f"#{rid} rejected.")
elif role == "Collector":
    who = st.selectbox("Your name", ["Rashid", "Aslam"])
    tasks = df[(df.status == "Assigned") & (df.collector == who)].sort_values("priority", ascending=False)
    if tasks.empty:
        st.info("No tasks for you right now.")
    for rid, row in tasks.iterrows():
        with st.container(border=True):
            card(rid, row)
            after = st.file_uploader("After photo", type=["jpg", "jpeg", "png"], key=f"p{rid}")
            if st.button("Mark cleaned", key=f"c{rid}", disabled=after is None):
                db.move(rid, "Cleaned", after_photo=keep(after))
                flash(f"#{rid} is waiting for a resident to confirm.")
else:
    if df.empty:
        st.info("No reports yet. Send one, or add sample data from the sidebar.")
        st.stop()
    a, b, c, d = st.columns(4)
    a.metric("Total reports", len(df))
    b.metric("Still open", int(df.status.isin(analysis.OPEN).sum()))
    c.metric("Average days to clean", "-" if df.clean_days.isna().all() else f"{df.clean_days.mean():.1f}")
    d.metric("Times reopened", int(df.reopens.sum()))
    st.subheader("Where spots are still open")
    spots = analysis.area_map(df)
    if not spots.empty:
        st.map(spots, latitude="lat", longitude="lon", size="size", color="#d1495b")
    st.caption("Each circle marks an area, not an exact spot. Bigger means more open reports.")
    left, right = st.columns(2)
    left.subheader("Reports by area")
    left.bar_chart(df.area.value_counts(), color="#0f7b5f")
    right.subheader("Days to clean, by area")
    right.bar_chart(df.groupby("area").clean_days.mean().dropna(), color="#d18a00")
    st.subheader("Spots that fill up again")
    st.dataframe(analysis.repeat_spots(df), hide_index=True)
    st.download_button("Download data (CSV)", df.to_csv(), "reports.csv")
