function Events() {
  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h2>Events</h2>
          <p>View detected events from your cameras.</p>
        </div>
      </div>

      <section className="panel">
        <div className="panel-header">
          <h3>Event Log</h3>
          <button className="secondary-button">Refresh</button>
        </div>

        <div className="table-wrapper">
          <table>
            <thead>
              <tr>
                <th>Event</th>
                <th>Camera</th>
                <th>Zone</th>
                <th>Time</th>
                <th>Status</th>
              </tr>
            </thead>

            <tbody>
              <tr>
                <td>Person Detected</td>
                <td>Camera 01</td>
                <td>Entrance</td>
                <td>10:32 AM</td>
                <td>
                  <span className="badge success">Processed</span>
                </td>
              </tr>

              <tr>
                <td>Vehicle Detected</td>
                <td>Camera 02</td>
                <td>Parking</td>
                <td>10:41 AM</td>
                <td>
                  <span className="badge success">Processed</span>
                </td>
              </tr>

              <tr>
                <td>Motion Detected</td>
                <td>Camera 03</td>
                <td>Hall</td>
                <td>11:02 AM</td>
                <td>
                  <span className="badge warning">Pending</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export default Events;