Queue based communication between app and server for sync of game play state.
Must include time to ensure packages are added in the right order, or ignored if obsolete.
App must hold all queue item if no response from server or offline and resend all when online again or server starts responding.