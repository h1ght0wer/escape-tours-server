Server for this app should provide connection between users of the app
Host both the lobbies for active stories and the catalogue of stories available to the users to choose from
Server should be hosted via a docker container running on Unraid
It would be preferable to reuse existing features from whatever engine is used for the app, such as a package manager for the catalogue of stories or JSON on no built-in feature exist.

Server should a simple GUI to monitor active stories which step they are on and who is in the lobby

Server handles lobbies:

*   Generating join codes
    
*   Validating join codes
    
*   Adding user to the correct lobby based on join code
    
*   Updating story state to the whole lobby when host updates the state
    

Server handles story catalogue:

*   Stores all available stories
    
*   Handles different types of request, such as get all solo stories or get all group stories
    
*   Validating format of new stories added
    
*   Storing statistics about story usage
    

### Error Handling

*   Server downtime recovery
    
*   Connection loss and retry logic
    
*   Validation failures for story submissions